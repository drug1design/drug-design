"""Train the served DTI activity classifier on experimentally measured labels.

This replaces two earlier exploratory classifiers that scored below chance on
their own holdouts (``train_dti_deep_learning.py`` and
``benchmark_dti_models.py``). Two things were wrong with them:

1. Their negatives were random unrecorded compound-protein pairs, which are not
   confirmed inactive. A pair can be absent from ChEMBL because nobody measured
   it, so a model that learns the label learns reporting bias, not chemistry.
2. The Dual-GRU trained on 1,000 of the 20,394 available positive pairs for two
   epochs over character embeddings.

Here both classes are experimentally measured. The labelled pairs come from
``build_activity_dataset.py``, which merges ChEMBL, DAVIS and BindingDB_Kd onto
one -log10 molar affinity scale: active at >= 6, inactive at <= 5, and the open
band between them excluded as ambiguous rather than forced into a class.
Features are chemistry-aware (Morgan fingerprints plus hashed protein 3-mers)
instead of raw character embeddings.

Three splits are evaluated and all three are reported:

* ``random`` - held-out pairs; measures interpolation over the measured space.
* ``cold_compound`` - held-out compounds; measures generalization to new
  chemistry against known targets.
* ``cold_protein`` - held-out targets, restricted to targets that carry a usable
  mix of both classes so the holdout can actually be ranked. On the ChEMBL
  snapshot alone only four targets cleared that bar, which is why DAVIS and
  BindingDB_Kd were merged in.

The model is a retrospective screen over published measurements. It is not
prospective or clinical validation.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import rdFingerprintGenerator
from sklearn.ensemble import HistGradientBoostingClassifier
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

DATASET_PATH = ROOT.parent / "data" / "processed" / "activity_dataset.csv"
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
BOOSTER = {
    # A random forest was the first model tried here and it generalized badly to
    # targets it had never seen: on a held-out validation cold-target split of
    # this dataset it reached ROC AUC 0.805, against 0.856 for plain logistic
    # regression on the same features and 0.888 for this booster. Deep forest
    # trees key on individual targets, which the cold-target split then takes
    # away. Wider boosted trees kept helping up to 127 leaves and then flattened
    # inside the noise of the split (255 leaves measured 0.888, 511 leaves
    # 0.887), and 255-leaf trees over 3,073 features exhausted the training
    # machine's memory, so the width stays at 127.
    # reports/dti_classifier_model_search.md records every configuration tried,
    # including the ones that lost.
    "max_iter": 250,
    "learning_rate": 0.1,
    "max_leaf_nodes": 127,
    # One histogram per node over 3,073 features costs 24 bytes a bin, so the
    # default 255 bins ran the training machine out of memory. 64 bins fit, and
    # cost 0.008 ROC AUC on the validation cold-target split.
    "max_bins": 64,
    "random_state": SEED,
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


def load_dataset(path: Path):
    """Read the merged, cleaned dataset produced by build_activity_dataset.py."""
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} is missing. Run scripts/build_activity_dataset.py first."
        )
    frame = pd.read_csv(path)
    required = {"smiles", "sequence", "label"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Unexpected dataset schema: {frame.columns.tolist()}")
    return frame


def build_matrix(frame: pd.DataFrame):
    """Featurize every pair, caching one fingerprint per compound and one
    profile per target so each distinct entity is encoded once.

    The matrix is preallocated as float32 and filled row by row. Collecting the
    rows in a list and stacking them afterwards held two copies of a 139k x 3073
    matrix at once, which exhausted the training machine's memory.
    """
    fingerprints: dict[str, np.ndarray | None] = {}
    profiles: dict[str, np.ndarray | None] = {}
    width = FEATURE_SPEC["input_width"]
    features = np.empty((len(frame), width), dtype=np.float32)
    labels, compound_keys, protein_keys = [], [], []
    kept = 0
    for smiles, sequence, label in zip(frame["smiles"], frame["sequence"], frame["label"]):
        if smiles not in fingerprints:
            fingerprints[smiles] = fingerprint(smiles)
        if sequence not in profiles:
            profiles[sequence] = _protein_kmer_encoding(
                protein_sequence(sequence), PROTEIN_FEATURES
            )
        compound = fingerprints[smiles]
        protein = profiles[sequence]
        if compound is None or protein is None:
            continue
        features[kept, : len(compound)] = compound
        features[kept, len(compound) :] = protein
        kept += 1
        labels.append(int(label))
        compound_keys.append(smiles)
        protein_keys.append(sequence)
    return (
        features[:kept],
        np.asarray(labels, dtype=np.int64),
        np.asarray(compound_keys),
        np.asarray(protein_keys),
    )


MIN_RANKABLE_ROWS = 30
MIN_RANKABLE_MINORITY_SHARE = 0.15


def rankable_targets(keys: np.ndarray, labels: np.ndarray):
    """Targets whose own records carry enough of both classes to be ranked.

    A held-out target is only informative if its measurements include both
    binders and non-binders in some quantity. A target recorded as 98% active
    gives a holdout where accuracy restates the class balance and ROC AUC rests
    on a handful of rows.
    """
    eligible = []
    for key in np.unique(keys):
        target_labels = labels[keys == key]
        if len(target_labels) < MIN_RANKABLE_ROWS:
            continue
        positives = int(target_labels.sum())
        minority = min(positives, len(target_labels) - positives)
        if minority / len(target_labels) >= MIN_RANKABLE_MINORITY_SHARE:
            eligible.append(key)
    return np.asarray(eligible)


def entity_holdout(keys: np.ndarray, labels: np.ndarray, rankable_only: bool):
    """Hold out a fraction of distinct entities, seeded for reproducibility.

    With ``rankable_only`` the holdout is drawn from targets that carry a usable
    mix of both classes; every other pair of those targets still leaves the
    training side, so no held-out target is seen during fitting.
    """
    eligible = rankable_targets(keys, labels) if rankable_only else np.unique(keys)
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
    for name, keys, rankable_only, description in (
        ("cold_compound", compound_ids, False, "held-out compounds; no training pair shares a compound"),
        (
            "cold_protein",
            protein_ids,
            True,
            "held-out targets carrying a usable mix of both classes; no training pair shares a target",
        ),
    ):
        train, test, count = entity_holdout(keys, labels, rankable_only)
        splits[name] = {
            "train": train,
            "test": test,
            "description": description,
            "held_out_entities": count,
        }
    return splits


def rankable_target_census(labels, protein_ids, min_rows=MIN_RANKABLE_ROWS,
                           min_minority_share=MIN_RANKABLE_MINORITY_SHARE):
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
    parser.add_argument("--max-iter", type=int, default=BOOSTER["max_iter"])
    parser.add_argument(
        "--skip-splits",
        action="store_true",
        help="Fit and save the serving model without the split evaluations.",
    )
    args = parser.parse_args()

    frame = load_dataset(DATASET_PATH)
    print(
        f"measured pairs={len(frame)} compounds={frame['smiles'].nunique()} "
        f"targets={frame['sequence'].nunique()}",
        flush=True,
    )
    features, labels, compound_ids, protein_ids = build_matrix(frame)
    print(
        f"features={features.shape} positive_rate={labels.mean():.4f}",
        flush=True,
    )

    parameters = {**BOOSTER, "max_iter": args.max_iter}
    split_report = {}
    if not args.skip_splits:
        for name, split in build_splits(labels, compound_ids, protein_ids).items():
            train, test = split["train"], split["test"]
            if len(np.unique(labels[test])) < 2:
                split_report[name] = {"status": "skipped: holdout has a single class"}
                print(f"{name}: skipped, holdout has a single class", flush=True)
                continue
            started = time.time()
            model = HistGradientBoostingClassifier(**parameters)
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
    model = HistGradientBoostingClassifier(**parameters)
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
        "model": (
            "HistGradientBoostingClassifier on Morgan fingerprints and hashed "
            "protein 3-mers"
        ),
        "model_file": MODEL_PATH.name,
        "task": "Classify a compound-target pair as measured-active or measured-inactive.",
        "positive_rule": f"strongest measured affinity >= {ACTIVE_THRESHOLD} (-log10 molar)",
        "negative_rule": (
            f"strongest measured affinity <= {INACTIVE_THRESHOLD}; experimentally measured, "
            "not assumed from absence of a record"
        ),
        "excluded_rule": (
            f"affinity strictly between {INACTIVE_THRESHOLD} and {ACTIVE_THRESHOLD} "
            "excluded as ambiguous"
        ),
        "source": "data/processed/activity_dataset.csv (ChEMBL + DAVIS + BindingDB_Kd)",
        "source_report": "reports/activity_dataset_cleaning.json",
        "seed": SEED,
        "holdout_fraction": HOLDOUT_FRACTION,
        "feature_spec": FEATURE_SPEC,
        "model_parameters": parameters,
        "labelled_pairs": int(len(labels)),
        "positive_rate": float(labels.mean()),
        "unique_compounds": int(len(np.unique(compound_ids))),
        "unique_targets": int(len(np.unique(protein_ids))),
        "rows_per_source": {
            source: int(count)
            for source, count in sorted(
                frame["sources"].str.split("|").explode().value_counts().items()
            )
        }
        if "sources" in frame.columns
        else None,
        "serving_model_split": "random",
        "serving_training_rows": int(len(serving_split["train"])),
        "splits": split_report,
        "cold_protein_holdout_basis": {
            **rankable_target_census(labels, protein_ids),
            "note": (
                "The cold-protein holdout is drawn only from targets carrying a usable mix of "
                "both classes, so its ROC AUC measures real ranking on unseen targets rather "
                "than restating a class balance. Merging DAVIS and BindingDB_Kd into the "
                "dataset is what made that holdout possible: on the ChEMBL snapshot alone only "
                "4 of 120 targets cleared this bar."
            ),
        },
        "supersedes": [
            "dti_metrics.json (Dual-GRU, ROC AUC 0.477 on its own holdout)",
            "dti_benchmark_metrics.json (hashed character n-gram logistic regression, ROC AUC 0.464)",
        ],
        "limitations": [
            "A large share of the negatives sit on the assays' 10,000 nM censoring floor, which "
            "records 'no binding detected at the highest concentration tested' rather than an "
            "exact weak affinity.",
            "Merged sources were measured under different assay protocols; affinities agree in "
            "scale, not in protocol.",
            "Published measurements are biased towards targets and chemotypes that have been "
            "studied, so the dataset is not a random sample of chemical space.",
            "The protein side is amino-acid-composition and 3-mer statistics, which carry no "
            "explicit structural or binding-site information.",
            "Retrospective evaluation only; not prospective or clinical validation.",
        ],
    }
    if METRICS_PATH.exists():
        report["previous_metrics_replaced"] = True
    METRICS_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MODEL_PATH.name} and {METRICS_PATH.name}", flush=True)


if __name__ == "__main__":
    main()
