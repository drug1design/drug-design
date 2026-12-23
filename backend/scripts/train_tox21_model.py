"""Train the Tox21 assay classifiers from public SMILES data.

The earlier version embedded each SMILES string as hashed character 2-4 grams
and trained one small multi-task neural network over them. Character n-grams of
a SMILES string are a text feature, not a molecular one: two spellings of the
same molecule give different features, and a substructure that drives toxicity
is spread across unrelated buckets. That model reached a macro ROC AUC of
0.7918 over the 12 assays.

This version featurizes each molecule with RDKit instead - Morgan fingerprints
at two radii, MACCS structural keys and physicochemical descriptors - and fits
one random forest per assay. It also drops the torch dependency, so the ADMET
endpoint can be served from the same scikit-learn runtime as the affinity
models rather than being disabled in deployment to keep the image small.

Unlabelled assays stay unlabelled: each forest is fitted and scored only on the
molecules that carry a measured label for its own assay.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import time
from pathlib import Path

import joblib
import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import Descriptors, MACCSkeys, rdFingerprintGenerator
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

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "admet" / "tox21.csv.gz"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "tox21_model.joblib"
METRICS_PATH = MODEL_DIR / "tox21_metrics.json"

RANDOM_SEED = 42
TEST_FRACTION = 0.2
MORGAN2_BITS = 2048
MORGAN3_BITS = 1024
FOREST = {
    # 300 trees with a leaf floor of 5 matches a 500-tree, single-sample-leaf
    # forest on macro ROC AUC while keeping the shipped bundle about a third of
    # the size, which matters because the API image carries it.
    "n_estimators": 300,
    "min_samples_leaf": 5,
    "max_features": "sqrt",
    "class_weight": "balanced_subsample",
    "random_state": RANDOM_SEED,
    "n_jobs": -1,
}
# Cheap, well-defined descriptors; anything that can return NaN is zero-filled.
DESCRIPTOR_NAMES = [
    "MolWt", "MolLogP", "TPSA", "NumHDonors", "NumHAcceptors", "NumRotatableBonds",
    "RingCount", "FractionCSP3", "HeavyAtomCount", "NumAromaticRings",
    "NumSaturatedRings", "NHOHCount", "NOCount", "BalabanJ", "BertzCT", "Chi0n",
    "Chi1n", "Kappa1", "Kappa2", "Kappa3", "LabuteASA", "MaxPartialCharge",
    "MinPartialCharge", "qed", "HallKierAlpha", "MolMR",
]

_MORGAN2 = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=MORGAN2_BITS)
_MORGAN3 = rdFingerprintGenerator.GetMorganGenerator(radius=3, fpSize=MORGAN3_BITS)
_DESCRIPTORS = [(name, function) for name, function in Descriptors._descList if name in set(DESCRIPTOR_NAMES)]
FEATURE_SPEC = {
    "fingerprints": (
        f"RDKit Morgan radius=2 ({MORGAN2_BITS} bits), Morgan radius=3 ({MORGAN3_BITS} bits), "
        "MACCS structural keys (167 bits)"
    ),
    "descriptors": sorted(name for name, _ in _DESCRIPTORS),
    "input_width": MORGAN2_BITS + MORGAN3_BITS + 167 + len(_DESCRIPTORS),
}


def featurize(smiles: str):
    """Return the feature vector for one SMILES string, or None if unparsable."""
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return None
    morgan2 = np.zeros((MORGAN2_BITS,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(_MORGAN2.GetFingerprint(molecule), morgan2)
    morgan3 = np.zeros((MORGAN3_BITS,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(_MORGAN3.GetFingerprint(molecule), morgan3)
    maccs = np.zeros((167,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(MACCSkeys.GenMACCSKeys(molecule), maccs)
    descriptors = np.empty(len(_DESCRIPTORS), dtype=np.float32)
    for index, (_, function) in enumerate(_DESCRIPTORS):
        try:
            value = float(function(molecule))
        except Exception:  # noqa: BLE001 - RDKit descriptors raise assorted errors
            value = 0.0
        descriptors[index] = value if np.isfinite(value) else 0.0
    return np.concatenate(
        (morgan2.astype(np.float32), morgan3.astype(np.float32), maccs.astype(np.float32), descriptors)
    )


def load_rows():
    """Read the DeepChem Tox21 export, one row per distinct raw SMILES string."""
    with gzip.open(DATA_PATH, "rt", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        tasks = [name for name in reader.fieldnames if name not in ("mol_id", "smiles")]
        rows = []
        seen = set()
        for row in reader:
            smiles = (row.get("smiles") or "").strip()
            if not smiles or smiles in seen:
                continue
            seen.add(smiles)
            labels = []
            for task in tasks:
                value = (row.get(task) or "").strip()
                labels.append(float(value) if value in ("0", "1") else float("nan"))
            rows.append((smiles, labels))
    return tasks, rows


def build_matrix(rows):
    features, labels = [], []
    unparsable = 0
    for smiles, row_labels in rows:
        vector = featurize(smiles)
        if vector is None:
            unparsable += 1
            continue
        features.append(vector)
        labels.append(row_labels)
    return np.stack(features), np.asarray(labels, dtype=np.float32), unparsable


def assay_metrics(truth: np.ndarray, probabilities: np.ndarray):
    predictions = (probabilities >= 0.5).astype(int)
    positive_rate = float(truth.mean())
    return {
        "samples": int(len(truth)),
        "positives": int(truth.sum()),
        "threshold": 0.5,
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
    args = parser.parse_args()
    parameters = {**FOREST, "n_estimators": args.trees}

    random.seed(RANDOM_SEED)
    tasks, rows = load_rows()
    random.shuffle(rows)
    cut = max(1, round(len(rows) * (1 - TEST_FRACTION)))
    train_rows, test_rows = rows[:cut], rows[cut:]
    started = time.time()
    train_features, train_labels, train_unparsable = build_matrix(train_rows)
    test_features, test_labels, test_unparsable = build_matrix(test_rows)
    print(
        f"tasks={len(tasks)} train={len(train_features)} test={len(test_features)} "
        f"unparsable={train_unparsable + test_unparsable} featurized_in={time.time() - started:.0f}s",
        flush=True,
    )

    models = {}
    task_metrics = {}
    for index, task in enumerate(tasks):
        train_mask = np.isfinite(train_labels[:, index])
        test_mask = np.isfinite(test_labels[:, index])
        y_train = train_labels[train_mask, index].astype(int)
        y_test = test_labels[test_mask, index].astype(int)
        if len(np.unique(y_train)) < 2:
            task_metrics[task] = {"samples": int(len(y_test)), "status": "skipped: single class in training"}
            continue
        model = RandomForestClassifier(**parameters)
        model.fit(train_features[train_mask], y_train)
        models[task] = model
        if len(np.unique(y_test)) < 2:
            task_metrics[task] = {"samples": int(len(y_test)), "status": "holdout has a single class"}
            continue
        probabilities = model.predict_proba(test_features[test_mask])[:, 1]
        task_metrics[task] = assay_metrics(y_test, probabilities)
        print(
            f"{task}: roc_auc={task_metrics[task]['roc_auc']:.4f} "
            f"balanced_accuracy={task_metrics[task]['balanced_accuracy']:.4f} "
            f"accuracy={task_metrics[task]['accuracy']:.4f}",
            flush=True,
        )

    measured = [metrics["roc_auc"] for metrics in task_metrics.values() if metrics.get("roc_auc") is not None]
    macro_roc_auc = float(np.mean(measured)) if measured else 0.0
    macro_balanced_accuracy = float(
        np.mean([m["balanced_accuracy"] for m in task_metrics.values() if m.get("balanced_accuracy") is not None])
    ) if measured else 0.0

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "models": models,
            "tasks": tasks,
            "feature_spec": FEATURE_SPEC,
            "morgan2_bits": MORGAN2_BITS,
            "morgan3_bits": MORGAN3_BITS,
            "descriptor_names": [name for name, _ in _DESCRIPTORS],
            "model_parameters": parameters,
            "macro_roc_auc": macro_roc_auc,
        },
        MODEL_PATH,
        compress=3,
    )

    report = {
        "model": "Per-assay RandomForestClassifier on RDKit fingerprints and descriptors",
        "model_file": MODEL_PATH.name,
        "source": "DeepChem public Tox21 dataset",
        "source_url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz",
        "source_license_note": "Verify source dataset licensing and attribution before redistribution.",
        "split": "random split over unique raw SMILES strings",
        "seed": RANDOM_SEED,
        "training_samples": int(len(train_features)),
        "test_samples": int(len(test_features)),
        "feature_spec": FEATURE_SPEC,
        "model_parameters": parameters,
        "macro_roc_auc": macro_roc_auc,
        "macro_balanced_accuracy": macro_balanced_accuracy,
        "previous_model": {
            "model": "Tox21 multi-task SMILES character n-gram neural classifier",
            "macro_roc_auc": 0.7918288355521911,
            "replaced_because": "Character n-grams of SMILES text are not a molecular representation.",
        },
        "tasks": task_metrics,
        "limitations": [
            "12 specific in-vitro assay endpoints; not a complete ADMET profile.",
            "Unlabelled assays are masked; the split is by raw SMILES and may still contain "
            "structural analogues across splits.",
            "Most assays are heavily imbalanced, so per-assay accuracy sits near the majority "
            "class rate; read ROC AUC and balanced accuracy instead.",
            "In-vitro assay activity is not a prediction of human toxicity.",
        ],
    }
    METRICS_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"macro_roc_auc={macro_roc_auc:.4f} macro_balanced_accuracy={macro_balanced_accuracy:.4f}",
        flush=True,
    )
    print(f"wrote {MODEL_PATH.name} and {METRICS_PATH.name}", flush=True)


if __name__ == "__main__":
    main()
