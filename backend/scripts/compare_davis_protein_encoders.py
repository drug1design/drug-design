"""Compare composition and hashed 3-mer RF encoders on Davis cold-protein data."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = ROOT / "backend"
for entry in (ROOT, BACKEND_ROOT):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from app.services.dti_baseline import (
    AA,
    MODEL_DIR,
    _domain_thresholds,
    _fingerprint,
    _protein_encoding,
    _protein_kmer_encoding,
)
from src.evaluation.metrics import regression_metrics

DATA_PATH = ROOT / "data/processed/davis_clean.csv"
SPLITS_PATH = ROOT / "data/processed/splits.json"
BASELINE_PATH = ROOT / "reports/baseline_results.json"
REPORT_PATH = ROOT / "reports/protein_encoder_comparison.md"
SERVED_MODEL_PATH = MODEL_DIR / "davis_served.joblib"
SERVED_METRICS_PATH = MODEL_DIR / "served_metrics.json"
PARAMETERS = {
    "n_estimators": 200,
    "max_features": 0.33,
    "min_samples_leaf": 2,
    "random_state": 42,
    "n_jobs": -1,
}
FEATURE_SPEC = {
    "compound": "RDKit Morgan fingerprint, radius=2, 512 bits",
    "target": "20-standard-amino-acid 3-mer counts hashed by zlib.crc32 to 1024 dimensions, L2-normalized, plus log1p(length)/10",
    "protein_hash": "zlib.crc32(ASCII 3-mer) modulo 1024; stable across Python processes",
    "input_width": 1537,
}
METRIC_KEYS = ("mse", "rmse", "concordance_index", "pearson", "spearman")


def feature_matrices(frame):
    fps = {}
    old_proteins = {}
    new_proteins = {}
    target_rows = frame[["target_id", "sequence"]].drop_duplicates()
    if target_rows["target_id"].duplicated(keep=False).any():
        raise ValueError("One target_id maps to different sequences")
    for smiles in frame["smiles"].drop_duplicates():
        fp = _fingerprint(str(smiles))
        if fp is None:
            raise ValueError(f"Invalid SMILES: {smiles}")
        fps[str(smiles)] = fp.astype(np.float32)
    for target_id, sequence in target_rows.itertuples(index=False, name=None):
        old = _protein_encoding(str(sequence))
        new = _protein_kmer_encoding(str(sequence), 1024)
        if old is None:
            raise ValueError(f"Target {target_id} has no valid amino-acid sequence")
        old_proteins[str(target_id)] = old.astype(np.float32)
        new_proteins[str(target_id)] = new.astype(np.float32)

    old_x = np.empty((len(frame), 512 + 21), dtype=np.float32)
    new_x = np.empty((len(frame), 512 + 1025), dtype=np.float32)
    for index, (smiles, target_id) in enumerate(frame[["smiles", "target_id"]].itertuples(index=False, name=None)):
        fp = fps[str(smiles)]
        old_x[index, :512] = fp
        old_x[index, 512:] = old_proteins[str(target_id)]
        new_x[index, :512] = fp
        new_x[index, 512:] = new_proteins[str(target_id)]
    return old_x, new_x, old_proteins, new_proteins


def nearest_neighbor_cosine(profiles: dict[str, np.ndarray], target_ids) -> dict:
    ids = sorted(set(str(target) for target in target_ids))
    matrix = np.stack([profiles[target] for target in ids]).astype(np.float64)
    norms = np.linalg.norm(matrix, axis=1)
    cosine = matrix @ matrix.T / np.maximum(norms[:, None] * norms[None, :], 1e-12)
    np.fill_diagonal(cosine, -np.inf)
    nearest = cosine.max(axis=1)
    return {
        "protein_count": len(ids),
        "min": float(nearest.min()),
        "median": float(np.median(nearest)),
        "method": "cosine over full encoder output; nearest different target_id, self-comparison excluded",
    }


def evaluate(X, frame, indices, split_name):
    train_idx = indices["train"]
    test_idx = indices["test"]
    if not set(train_idx).isdisjoint(test_idx):
        raise AssertionError(f"{split_name}: train/test index overlap")
    train_rows = frame.iloc[train_idx]
    test_rows = frame.iloc[test_idx]
    model = RandomForestRegressor(**PARAMETERS)
    model.fit(X[train_idx], train_rows["y"].to_numpy(dtype=float))
    pred = model.predict(X[test_idx])
    metrics = regression_metrics(test_rows["y"].to_numpy(dtype=float), pred)
    return model, metrics


def baseline_rows():
    payload = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    return {
        split: next(
            row for row in payload["results"]
            if row["split"] == split and row["baseline"] == "B3 per-drug mean"
        )
        for split in ("random", "cold_protein", "cold_drug")
    }


def fmt(value):
    return "N/A" if value is None or not np.isfinite(value) else f"{value:.6f}"


def oob_calibration(model, X, y):
    count = np.zeros(len(y), dtype=np.uint16)
    total = np.zeros(len(y), dtype=np.float64)
    total_sq = np.zeros(len(y), dtype=np.float64)
    for estimator, sampled in zip(model.estimators_, model.estimators_samples_):
        inbag = np.zeros(len(y), dtype=bool)
        inbag[np.unique(sampled)] = True
        oob = np.flatnonzero(~inbag)
        values = estimator.predict(X[oob]).astype(np.float64)
        total[oob] += values
        total_sq[oob] += values * values
        count[oob] += 1
    usable = count > 1
    if int(usable.sum()) < int(0.8 * len(y)):
        raise RuntimeError(f"Too few out-of-bag calibration predictions: {int(usable.sum())}")
    mean = total[usable] / count[usable]
    variance = np.maximum(total_sq[usable] / count[usable] - mean * mean, 0.0)
    spread = np.sqrt(variance)
    ratio = np.abs(y[usable] - mean) / np.maximum(spread, 1e-4)
    q90 = float(np.quantile(ratio, .90, method="higher"))
    return q90, {
        "method": "90th-percentile normalized residual calibrated from out-of-bag predictions on the serving training rows",
        "nominal_coverage": 0.90,
        "normalized_residual_quantile": q90,
        "oob_calibration_rows": int(usable.sum()),
    }


def save_new_served_model(frame, splits, split_metrics, per_drug_metrics, profiles):
    random_rows = splits["random"]["rows"]
    train_indices = list(random_rows["train"]) + list(random_rows["validation"])
    if not set(train_indices).isdisjoint(random_rows["test"]):
        raise AssertionError("Random test rows overlap final training rows")
    train = frame.iloc[train_indices]
    fingerprints = {
        str(smiles): _fingerprint(str(smiles)).astype(np.uint8)
        for smiles in train["smiles"].drop_duplicates()
    }
    protein_profiles = {
        str(target_id): _protein_kmer_encoding(str(sequence), 1024).astype(np.float32)
        for target_id, sequence in train[["target_id", "sequence"]].drop_duplicates().itertuples(index=False, name=None)
    }
    X = np.empty((len(train), 512 + 1025), dtype=np.float32)
    for i, (smiles, target_id) in enumerate(train[["smiles", "target_id"]].itertuples(index=False, name=None)):
        X[i, :512] = fingerprints[str(smiles)]
        X[i, 512:] = protein_profiles[str(target_id)]
    y = train["y"].to_numpy(dtype=float)
    model = RandomForestRegressor(**PARAMETERS).fit(X, y)
    q90, calibration = oob_calibration(model, X, y)
    train_fingerprints = np.unique(X[:, :512].astype(np.uint8), axis=0)
    train_protein_profiles = np.unique(X[:, 512:], axis=0).astype(np.float32)
    bundle = {
        "model": model,
        "dataset": "davis",
        "affinity_scale": "pKd (calculated from nM)",
        "feature_spec": FEATURE_SPEC,
        "feature_names": [f"morgan_bit_{i}" for i in range(512)] + [f"protein_3mer_hash_{i}" for i in range(1024)] + ["normalized_log_sequence_length"],
        "protein_encoder": "hashed_3mer_crc32_l2",
        "train_fingerprints": train_fingerprints,
        "train_protein_profiles": train_protein_profiles,
        "fp_bits": 512,
        "conformal_q90": q90,
        "uncertainty_calibration": calibration,
        "model_parameters": PARAMETERS,
        "domain_thresholds": {},
        "metadata": {
            "trained_on": "data/processed/davis_clean.csv",
            "split": "random train + validation; test rows excluded from model fitting and calibration",
            "training_rows": len(train),
            "training_unique_compounds": int(train["smiles"].nunique()),
            "training_unique_targets": int(train["target_id"].nunique()),
            "test_metrics": split_metrics,
            "per_drug_mean_test_metrics": {
                split: {key: per_drug_metrics[split].get(key) for key in METRIC_KEYS}
                for split in ("random", "cold_protein", "cold_drug")
            },
            "cold_protein_ci_margin": (
                split_metrics["cold_protein"]["concordance_index"]
                - per_drug_metrics["cold_protein"]["concordance_index"]
            ),
        },
    }
    bundle["domain_thresholds"] = _domain_thresholds(bundle, persist=False)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".davis_served_", suffix=".joblib", dir=MODEL_DIR)
    os.close(fd)
    try:
        joblib.dump(bundle, temporary, compress=3)
        with open(temporary, "rb+") as handle:
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, SERVED_MODEL_PATH)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    metrics = {
        "model": "RandomForestRegressor",
        "model_file": SERVED_MODEL_PATH.name,
        "model_parameters": PARAMETERS,
        "feature_spec": FEATURE_SPEC,
        "protein_encoder": "hashed_3mer_crc32_l2",
        "training": bundle["metadata"],
        "uncertainty_calibration": calibration,
        "domain_thresholds": bundle["domain_thresholds"],
        "test_metrics": split_metrics,
    }
    temp_metrics = SERVED_METRICS_PATH.with_suffix(".json.tmp")
    with temp_metrics.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(metrics, handle, indent=2, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_metrics, SERVED_METRICS_PATH)
    print(f"Updated served model: {SERVED_MODEL_PATH}", flush=True)
    print(f"Updated served metrics: {SERVED_METRICS_PATH}", flush=True)
    return bundle


def main():
    frame = pd.read_csv(DATA_PATH)
    split_data = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    splits = split_data["splits"]
    if len(frame) != 25772:
        print(f"NOTE: dataset has {len(frame)} rows (expected current Davis count 25772)")
    per_drug = baseline_rows()

    print("Building both feature matrices for all rows...")
    old_X, new_X, old_profiles, new_profiles = feature_matrices(frame)
    print(f"Old feature matrix: {old_X.shape}; new feature matrix: {new_X.shape}")
    cp_indices = splits["cold_protein"]["rows"]
    train_targets = frame.iloc[cp_indices["train"]]["target_id"].unique()
    old_cos = nearest_neighbor_cosine(old_profiles, train_targets)
    new_cos = nearest_neighbor_cosine(new_profiles, train_targets)
    print("TRAINING-PROTEIN NEAREST-NEIGHBOR COSINE")
    print(f"old composition+length: min={old_cos['min']:.6f}, median={old_cos['median']:.6f}, n={old_cos['protein_count']}")
    print(f"new hashed 3-mer+length: min={new_cos['min']:.6f}, median={new_cos['median']:.6f}, n={new_cos['protein_count']}")
    print("Cosine is computed on the full protein encoder output; self-target comparisons excluded.")
    if new_cos["min"] >= 0.9966:
        print("WARNING: new minimum cosine is not clearly below 0.9966.")
    else:
        print(f"New minimum cosine is below 0.9966 by {0.9966 - new_cos['min']:.6f}.")

    print("\nTraining old and new representations on cold_protein...")
    _, old_metrics = evaluate(old_X, frame, cp_indices, "cold_protein")
    _, new_metrics = evaluate(new_X, frame, cp_indices, "cold_protein")
    old_margin = float(old_metrics["concordance_index"] - per_drug["cold_protein"]["concordance_index"])
    new_margin = float(new_metrics["concordance_index"] - per_drug["cold_protein"]["concordance_index"])
    rows = [
        {"model": "old composition + length RF", **old_metrics, "margin": old_margin},
        {"model": "new hashed 3-mer RF", **new_metrics, "margin": new_margin},
        {"model": "per-drug mean", **{key: per_drug["cold_protein"].get(key) for key in METRIC_KEYS}, "margin": 0.0},
    ]
    print("\nCOLD_PROTEIN COMPARISON")
    print("| Model | MSE | RMSE | CI | Pearson | Spearman | CI margin vs per-drug |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        print("| " + row["model"] + " | " + " | ".join(fmt(row.get(key)) for key in (*METRIC_KEYS, "margin")) + " |")
    increases = new_margin > old_margin
    delta = new_margin - old_margin
    print(f"Does new representation increase the margin over per-drug mean? {'YES' if increases else 'NO'} ({delta:+.6f} CI).")

    comparison = {
        "dataset_rows": len(frame),
        "feature_shapes": {"old": list(old_X.shape), "new": list(new_X.shape)},
        "protein_nearest_neighbor_cosine": {"old": old_cos, "new": new_cos},
        "cold_protein": {"old_rf": old_metrics, "new_rf": new_metrics, "per_drug_mean": {key: per_drug["cold_protein"].get(key) for key in METRIC_KEYS}, "old_margin": old_margin, "new_margin": new_margin, "margin_increase": delta},
        "decision": "new wins" if increases else "retain current served model",
        "parameters": PARAMETERS,
    }
    report = [
        "# Davis protein encoder comparison",
        "",
        f"New nearest-neighbour cosine uses the full 1025-dimensional protein encoder output over {new_cos['protein_count']} cold-protein training targets; self-target comparisons are excluded.",
        "",
        "| Protein encoder | Nearest-neighbour cosine min | Median |",
        "|---|---:|---:|",
        f"| Old amino-acid composition + length | {old_cos['min']:.6f} | {old_cos['median']:.6f} |",
        f"| New hashed 3-mer + length | {new_cos['min']:.6f} | {new_cos['median']:.6f} |",
        "",
        "## cold_protein metrics",
        "",
        "| Model | MSE | RMSE | CI | Pearson | Spearman | CI margin vs per-drug |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        report.append("| " + row["model"] + " | " + " | ".join(fmt(row.get(key)) for key in (*METRIC_KEYS, "margin")) + " |")
    report.extend(["", f"Margin increase from new representation: **{delta:+.6f} CI**. Decision: **{'new wins' if increases else 'retain current served model'}**.", ""])

    new_test_metrics = None
    if increases:
        print("\nNew representation wins; evaluating its random and cold_drug metrics for served-model metadata.")
        _, random_new = evaluate(new_X, frame, splits["random"]["rows"], "random")
        _, cold_drug_new = evaluate(new_X, frame, splits["cold_drug"]["rows"], "cold_drug")
        new_test_metrics = {
            "random": random_new,
            "cold_protein": new_metrics,
            "cold_drug": cold_drug_new,
        }
        print("New representation test metrics (random / cold_protein / cold_drug):")
        for split_name, metrics in new_test_metrics.items():
            print(split_name + ": " + json.dumps(metrics, sort_keys=True))
        save_new_served_model(frame, splits, new_test_metrics, per_drug, new_profiles)
        report.extend([
            "",
            "## New-encoder held-out metrics",
            "",
            "| Split | MSE | RMSE | CI | Pearson | Spearman |",
            "|---|---:|---:|---:|---:|---:|",
        ])
        for split_name, metrics in new_test_metrics.items():
            report.append("| " + split_name + " | " + " | ".join(fmt(metrics[key]) for key in METRIC_KEYS) + " |")
        report.append("")
    else:
        print("The existing served model and served_metrics.json were left untouched.")

    REPORT_PATH.write_text("\n".join(report), encoding="utf-8")
    json_path = REPORT_PATH.with_suffix(".json")
    json_path.write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Report: {REPORT_PATH.relative_to(ROOT)}")
    print(f"Metrics: {json_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
