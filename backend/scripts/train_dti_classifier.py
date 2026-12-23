"""Train the served DTI activity classifier on experimentally measured labels.

This replaces two earlier exploratory classifiers that scored below chance on
their own holdouts (``train_dti_deep_learning.py`` and
``benchmark_dti_models.py``). Two things were wrong with them:

1. Their negatives were random unrecorded compound-protein pairs, which are not
   confirmed inactive. A pair can be absent from ChEMBL because nobody measured
   it, so a model that learns the label learns reporting bias, not chemistry.
2. The Dual-GRU trained on 1,000 of the 20,394 available positive pairs for two
   epochs over character embeddings.

Here both classes are experimentally measured: a compound-protein pair is
positive when its strongest recorded pChEMBL value is >= 6 and negative when it
is < 5. Pairs in the 5-6 band are excluded as ambiguous rather than forced into
a class. Features are chemistry-aware (Morgan fingerprints plus hashed protein
3-mers) instead of raw character embeddings.

Three splits are evaluated and all three are reported:

* ``random`` - held-out pairs; measures interpolation over the measured space.
* ``cold_compound`` - held-out compounds; measures generalization to new
  chemistry against known targets.
* ``cold_protein`` - held-out targets, restricted to targets that have both
  measured actives and measured inactives so the holdout is rankable.

The model is still a retrospective screen over ChEMBL records. It is not
prospective or clinical validation.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import time
from pathlib import Path

import joblib
import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import rdFingerprintGenerator
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.dti_baseline import _protein_kmer_encoding  # noqa: E402

RDLogger.DisableLog("rdApp.*")

DB_PATH = ROOT / "data" / "dti.db"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "dti_classifier.joblib"
METRICS_PATH = MODEL_DIR / "dti_classifier_metrics.json"

SEED = 42
FP_BITS = 2048
FP_RADIUS = 2
PROTEIN_FEATURES = 1024
ACTIVE_THRESHOLD = 6.0
INACTIVE_THRESHOLD = 5.0
HOLDOUT_FRACTION = 0.2
FOREST = {
    "n_estimators": 400,
    "min_samples_leaf": 2,
    "max_features": "sqrt",
    "class_weight": "balanced_subsample",
    "random_state": SEED,
    "n_jobs": -1,
}
FEATURE_SPEC = {
    "compound": f"RDKit Morgan fingerprint, radius={FP_RADIUS}, {FP_BITS} bits",
    "target": (
        f"CRC32-hashed protein 3-mer counts, {PROTEIN_FEATURES} buckets, L2-normalized, "
        "plus normalized log sequence length"
    ),
    "input_width": FP_BITS + PROTEIN_FEATURES + 1,
}

_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=FP_RADIUS, fpSize=FP_BITS)


def protein_sequence(value) -> str:
    """Strip FASTA headers and whitespace, matching the serving encoder."""
    return "".join(
        line.strip().upper()
        for line in str(value or "").splitlines()
        if line.strip() and not line.startswith(">")
    )


def fingerprint(smiles: str):
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return None
    bits = np.zeros((FP_BITS,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(_GENERATOR.GetFingerprint(molecule), bits)
    return bits


def load_labelled_pairs(db_path: Path):
    """Return measured active/inactive pairs plus the SMILES and FASTA lookups.

    The strongest recorded pChEMBL value per pair decides the label, so a pair
    measured several times is counted once and its best measurement wins.
    """
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """
        SELECT c.id AS compound_id, p.id AS protein_id, p.chembl_id AS protein_chembl_id,
               c.smiles, p.fasta, MAX(a.pchembl_value) AS best_pchembl
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE a.pchembl_value IS NOT NULL
          AND c.smiles IS NOT NULL AND c.smiles != ''
          AND p.fasta IS NOT NULL AND p.fasta != ''
        GROUP BY c.id, p.id
        """
    ).fetchall()
    connection.close()

    pairs = []
    smiles_by_compound: dict[int, str] = {}
    fasta_by_protein: dict[int, str] = {}
    ambiguous = 0
    for row in rows:
        value = row["best_pchembl"]
        if value >= ACTIVE_THRESHOLD:
            label = 1
        elif value < INACTIVE_THRESHOLD:
            label = 0
        else:
            ambiguous += 1
            continue
        pairs.append((row["compound_id"], row["protein_id"], label))
        smiles_by_compound[row["compound_id"]] = row["smiles"]
        fasta_by_protein[row["protein_id"]] = row["fasta"]
    return pairs, smiles_by_compound, fasta_by_protein, ambiguous


def build_matrix(pairs, smiles_by_compound, fasta_by_protein):
    """Featurize every pair, caching per compound and per protein."""
    fingerprints: dict[int, np.ndarray] = {}
    profiles: dict[int, np.ndarray] = {}
    features, labels, compound_ids, protein_ids = [], [], [], []
    for compound_id, protein_id, label in pairs:
        if compound_id not in fingerprints:
            fingerprints[compound_id] = fingerprint(smiles_by_compound[compound_id])
        if protein_id not in profiles:
            profiles[protein_id] = _protein_kmer_encoding(
                protein_sequence(fasta_by_protein[protein_id]), PROTEIN_FEATURES
            )
        compound = fingerprints[compound_id]
        protein = profiles[protein_id]
        if compound is None or protein is None:
            continue
        features.append(np.concatenate((compound.astype(np.float32), protein)))
        labels.append(label)
        compound_ids.append(compound_id)
        protein_ids.append(protein_id)
    return (
        np.stack(features),
        np.asarray(labels, dtype=np.int64),
        np.asarray(compound_ids),
        np.asarray(protein_ids),
    )


def entity_holdout(keys: np.ndarray, labels: np.ndarray, require_both_classes: bool):
    """Hold out a fraction of distinct entities, seeded for reproducibility.

    ``require_both_classes`` keeps only entities that have measured actives and
    measured inactives. Without it a cold-protein holdout can land on targets
    whose records are nearly all active, where ranking metrics are undefined in
    practice and accuracy only restates the class balance.
    """
    unique = np.unique(keys)
    if require_both_classes:
        eligible = np.asarray(
            [
                key
                for key in unique
                if labels[keys == key].min() == 0 and labels[keys == key].max() == 1
            ]
        )
    else:
        eligible = unique
    if not len(eligible):
        raise ValueError("No entity satisfies the holdout requirement.")
    shuffled = eligible.copy()
    np.random.default_rng(SEED).shuffle(shuffled)
    holdout = set(shuffled[: max(1, round(len(shuffled) * HOLDOUT_FRACTION))].tolist())
    mask = np.fromiter((key in holdout for key in keys), dtype=bool, count=len(keys))
    return np.flatnonzero(~mask), np.flatnonzero(mask), len(holdout)


def build_splits(labels, compound_ids, protein_ids):
    indexes = np.random.default_rng(SEED).permutation(len(labels))
    cut = int(len(labels) * (1 - HOLDOUT_FRACTION))
    splits = {
        "random": {
            "train": indexes[:cut],
            "test": indexes[cut:],
            "description": "held-out measured pairs",
            "held_out_entities": None,
        }
    }
    for name, keys, require_both, description in (
        ("cold_compound", compound_ids, False, "held-out compounds; no training pair shares a compound"),
        (
            "cold_protein",
            protein_ids,
            True,
            "held-out targets that have both measured actives and measured inactives",
        ),
    ):
        train, test, count = entity_holdout(keys, labels, require_both)
        splits[name] = {
            "train": train,
            "test": test,
            "description": description,
            "held_out_entities": count,
        }
    return splits


def rankable_target_census(labels, protein_ids, min_rows=30, min_minority_share=0.15):
    """Count targets whose measured records carry a usable mix of both classes.

    A cold-protein holdout is only informative when the held-out targets have
    enough of each class to rank. This census records how many targets in the
    snapshot clear that bar, so the cold-protein number can be read with the
    data limitation visible next to it.
    """
    rankable = 0
    for key in np.unique(protein_ids):
        target_labels = labels[protein_ids == key]
        if len(target_labels) < min_rows:
            continue
        minority = min(int(target_labels.sum()), len(target_labels) - int(target_labels.sum()))
        if minority / len(target_labels) >= min_minority_share:
            rankable += 1
    return {
        "minimum_rows": min_rows,
        "minimum_minority_share": min_minority_share,
        "targets_total": int(len(np.unique(protein_ids))),
        "targets_rankable": rankable,
    }


def evaluate(truth: np.ndarray, probabilities: np.ndarray, threshold: float = 0.5):
    predictions = (probabilities >= threshold).astype(int)
    positive_rate = float(truth.mean())
    return {
        "threshold": threshold,
        "test_positive_rate": positive_rate,
        "majority_class_accuracy": max(positive_rate, 1 - positive_rate),
        "roc_auc": float(roc_auc_score(truth, probabilities)),
        "average_precision": float(average_precision_score(truth, probabilities)),
        "accuracy": float(accuracy_score(truth, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, predictions)),
        "precision": float(precision_score(truth, predictions, zero_division=0)),
        "recall": float(recall_score(truth, predictions)),
        "f1": float(f1_score(truth, predictions)),
        "brier_score": float(brier_score_loss(truth, probabilities)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trees", type=int, default=FOREST["n_estimators"])
    parser.add_argument(
        "--skip-splits",
        action="store_true",
        help="Fit and save the serving model without the split evaluations.",
    )
    args = parser.parse_args()

    pairs, smiles_by_compound, fasta_by_protein, ambiguous = load_labelled_pairs(DB_PATH)
    print(
        f"measured pairs={len(pairs)} ambiguous_5_to_6_excluded={ambiguous} "
        f"compounds={len(smiles_by_compound)} targets={len(fasta_by_protein)}",
        flush=True,
    )
    features, labels, compound_ids, protein_ids = build_matrix(
        pairs, smiles_by_compound, fasta_by_protein
    )
    print(
        f"features={features.shape} positive_rate={labels.mean():.4f}",
        flush=True,
    )

    parameters = {**FOREST, "n_estimators": args.trees}
    split_report = {}
    if not args.skip_splits:
        for name, split in build_splits(labels, compound_ids, protein_ids).items():
            train, test = split["train"], split["test"]
            if len(np.unique(labels[test])) < 2:
                split_report[name] = {"status": "skipped: holdout has a single class"}
                print(f"{name}: skipped, holdout has a single class", flush=True)
                continue
            started = time.time()
            model = RandomForestClassifier(**parameters)
            model.fit(features[train], labels[train])
            probabilities = model.predict_proba(features[test])[:, 1]
            metrics = evaluate(labels[test], probabilities)
            split_report[name] = {
                "description": split["description"],
                "held_out_entities": split["held_out_entities"],
                "train_rows": int(len(train)),
                "test_rows": int(len(test)),
                "elapsed_seconds": round(time.time() - started, 3),
                **metrics,
            }
            print(
                f"{name}: roc_auc={metrics['roc_auc']:.4f} accuracy={metrics['accuracy']:.4f} "
                f"(majority {metrics['majority_class_accuracy']:.4f}) "
                f"balanced_accuracy={metrics['balanced_accuracy']:.4f} f1={metrics['f1']:.4f}",
                flush=True,
            )

    # The serving model is fit on the random split's training rows so that the
    # reported random-split metrics describe the artifact that is shipped.
    serving_split = build_splits(labels, compound_ids, protein_ids)["random"]
    model = RandomForestClassifier(**parameters)
    model.fit(features[serving_split["train"]], labels[serving_split["train"]])
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "task": "measured DTI activity classification",
            "feature_spec": FEATURE_SPEC,
            "fp_bits": FP_BITS,
            "fp_radius": FP_RADIUS,
            "protein_features": PROTEIN_FEATURES,
            "active_threshold": ACTIVE_THRESHOLD,
            "inactive_threshold": INACTIVE_THRESHOLD,
            "model_parameters": parameters,
        },
        MODEL_PATH,
        compress=3,
    )

    report = {
        "model": "RandomForestClassifier on Morgan fingerprints and hashed protein 3-mers",
        "model_file": MODEL_PATH.name,
        "task": "Classify a compound-target pair as measured-active or measured-inactive.",
        "positive_rule": f"strongest recorded pChEMBL >= {ACTIVE_THRESHOLD}",
        "negative_rule": f"strongest recorded pChEMBL < {INACTIVE_THRESHOLD} (experimentally measured, not assumed)",
        "excluded_rule": f"pChEMBL in [{INACTIVE_THRESHOLD}, {ACTIVE_THRESHOLD}) excluded as ambiguous",
        "source": "ChEMBL activity records in backend/data/dti.db",
        "seed": SEED,
        "holdout_fraction": HOLDOUT_FRACTION,
        "feature_spec": FEATURE_SPEC,
        "model_parameters": parameters,
        "labelled_pairs": int(len(labels)),
        "ambiguous_pairs_excluded": ambiguous,
        "positive_rate": float(labels.mean()),
        "unique_compounds": int(len(np.unique(compound_ids))),
        "unique_targets": int(len(np.unique(protein_ids))),
        "serving_model_split": "random",
        "serving_training_rows": int(len(serving_split["train"])),
        "splits": split_report,
        "cold_protein_data_limit": {
            **rankable_target_census(labels, protein_ids),
            "note": (
                "Almost every target in this snapshot is recorded as nearly all active or "
                "nearly all inactive, so the cold-protein holdout cannot be balanced and its "
                "accuracy only restates the class balance. Read its ROC AUC, not its accuracy. "
                "Cold-protein generalization is measured properly on DAVIS by the affinity "
                "regressor, not here."
            ),
        },
        "supersedes": [
            "dti_metrics.json (Dual-GRU, ROC AUC 0.477 on its own holdout)",
            "dti_benchmark_metrics.json (hashed character n-gram logistic regression, ROC AUC 0.464)",
        ],
        "limitations": [
            "Negatives are weak measured binders, not verified non-binders at every concentration.",
            "Cold-protein generalization stays far below the random and cold-compound splits; "
            "amino-acid-composition features carry little structural information about an unseen target.",
            "ChEMBL records are biased towards targets and chemotypes that have been studied.",
            "Retrospective evaluation only; not prospective or clinical validation.",
        ],
    }
    if METRICS_PATH.exists():
        report["previous_metrics_replaced"] = True
    METRICS_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MODEL_PATH.name} and {METRICS_PATH.name}", flush=True)


if __name__ == "__main__":
    main()
