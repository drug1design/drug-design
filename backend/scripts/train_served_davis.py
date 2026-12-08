"""Train the Davis serving forest on the repository random train+validation split."""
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BACKEND_ROOT = ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.dti_baseline import AA, MODEL_DIR, _domain_thresholds, _fingerprint, _protein_encoding

DATA_PATH = ROOT / "data/processed/davis_clean.csv"
SPLITS_PATH = ROOT / "data/processed/splits.json"
RF_REPORT = ROOT / "reports/rf_cold_results.md"
BASELINE_REPORT = ROOT / "reports/baseline_results.json"
MODEL_PATH = MODEL_DIR / "davis_served.joblib"
METRICS_PATH = MODEL_DIR / "served_metrics.json"
FEATURE_SPEC = {
    "compound": "RDKit Morgan fingerprint, radius=2, 512 bits",
    "target": "20 amino-acid composition fractions in ACDEFGHIKLMNPQRSTVWY order + normalized log sequence length (log1p(length)/10)",
    "input_width": 533,
}
PARAMETERS = {
    "n_estimators": 200,
    "max_features": 0.33,
    "min_samples_leaf": 2,
    "random_state": 42,
    "n_jobs": -1,
}


def load_rf_test_metrics() -> tuple[dict, dict]:
    """Read measured RF fold metrics from the completed cold-split report."""
    if not RF_REPORT.is_file():
        raise FileNotFoundError(f"Required completed report is missing: {RF_REPORT}")
    text = RF_REPORT.read_text(encoding="utf-8")
    metrics = {}
    for split in ("random", "cold_protein", "cold_drug"):
        marker = f"## {split}\n"
        if marker not in text:
            raise ValueError(f"No completed {split} section in {RF_REPORT}")
        section = text.split(marker, 1)[1].split("\n## ", 1)[0]
        row = next((line for line in section.splitlines() if line.startswith("| RandomForest |")), None)
        if row is None:
            raise ValueError(f"No RandomForest row for {split} in {RF_REPORT}")
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) != 6:
            raise ValueError(f"Malformed RandomForest metric row for {split}: {row}")
        if "N/A" in cells:
            raise ValueError(f"Incomplete RandomForest metrics for {split}: {row}")
        mse, rmse, ci, pearson, spearman = cells[1:]
        metrics[split] = {
            "mse": float(mse),
            "rmse": float(rmse),
            "concordance_index": float(ci),
            "pearson": float(pearson),
            "spearman": float(spearman),
        }
    baseline = json.loads(BASELINE_REPORT.read_text(encoding="utf-8"))
    per_drug = next(
        item["concordance_index"] for item in baseline["results"]
        if item["split"] == "cold_protein" and item["baseline"] == "B3 per-drug mean"
    )
    return metrics, {"cold_protein_per_drug_ci": float(per_drug)}


def oob_conformal_quantile(model, features: np.ndarray, y: np.ndarray) -> tuple[float, dict]:
    """Estimate a normalized residual quantile from each train row's OOB trees."""
    count = np.zeros(len(y), dtype=np.uint16)
    pred_sum = np.zeros(len(y), dtype=np.float64)
    pred_sq_sum = np.zeros(len(y), dtype=np.float64)
    for estimator, sampled_indices in zip(model.estimators_, model.estimators_samples_):
        in_bag = np.zeros(len(y), dtype=bool)
        in_bag[np.unique(sampled_indices)] = True
        oob = np.flatnonzero(~in_bag)
        if not len(oob):
            continue
        values = estimator.predict(features[oob]).astype(np.float64)
        pred_sum[oob] += values
        pred_sq_sum[oob] += values * values
        count[oob] += 1
    usable = count > 1
    if int(usable.sum()) < max(100, int(0.8 * len(y))):
        raise RuntimeError(f"Too few OOB predictions to calibrate uncertainty: {int(usable.sum())}/{len(y)}")
    mean = pred_sum[usable] / count[usable]
    variance = np.maximum(pred_sq_sum[usable] / count[usable] - mean * mean, 0.0)
    spread = np.sqrt(variance)
    normalized_residual = np.abs(y[usable] - mean) / np.maximum(spread, 1e-4)
    q90 = float(np.quantile(normalized_residual, 0.90, method="higher"))
    return q90, {
        "method": "90th-percentile normalized residual calibrated from out-of-bag predictions on the serving training rows",
        "nominal_coverage": 0.90,
        "normalized_residual_quantile": q90,
        "oob_calibration_rows": int(usable.sum()),
    }


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, newline="\n") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
        temp_name = handle.name
    os.replace(temp_name, path)


def main() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    split_data = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    frame = pd.read_csv(DATA_PATH)
    if split_data.get("row_count") != len(frame):
        raise ValueError("Split row_count does not match Davis data")
    random_split = split_data["splits"]["random"]["rows"]
    train_indices = list(random_split["train"]) + list(random_split["validation"])
    test_indices = set(random_split["test"])
    if not set(train_indices).isdisjoint(test_indices):
        raise AssertionError("Random test rows overlap serving train+validation rows")

    model_metrics, marginal = load_rf_test_metrics()
    train_rows = frame.iloc[train_indices]
    fingerprints_by_smiles = {}
    for smiles in train_rows["smiles"].drop_duplicates():
        fp = _fingerprint(str(smiles))
        if fp is None:
            raise ValueError(f"Invalid training SMILES: {smiles}")
        fingerprints_by_smiles[str(smiles)] = fp
    proteins_by_target = {}
    unique_targets = train_rows[["target_id", "sequence"]].drop_duplicates()
    if unique_targets["target_id"].duplicated(keep=False).any():
        raise ValueError("A target_id maps to multiple sequences")
    for target_id, sequence in unique_targets.itertuples(index=False, name=None):
        encoded = _protein_encoding(str(sequence))
        if encoded is None:
            raise ValueError(f"No valid amino acids for target {target_id}")
        proteins_by_target[str(target_id)] = encoded

    X = np.empty((len(train_rows), 512 + len(AA) + 1), dtype=np.float32)
    for row, (smiles, target_id) in enumerate(train_rows[["smiles", "target_id"]].itertuples(index=False, name=None)):
        X[row, :512] = fingerprints_by_smiles[str(smiles)]
        X[row, 512:] = proteins_by_target[str(target_id)]
    y = train_rows["y"].to_numpy(dtype=np.float64)

    print(f"Fit rows: {len(train_rows)} (random train + validation); reserved random test rows: {len(test_indices)}", flush=True)
    print(f"Feature matrix: {X.shape}; parameters={PARAMETERS}", flush=True)
    model = RandomForestRegressor(**PARAMETERS)
    model.fit(X, y)
    conformal_q90, uncertainty = oob_conformal_quantile(model, X, y)

    # Domain reference entities are drawn only from the final serving training rows.
    train_fingerprints = np.unique(X[:, :512].astype(np.uint8), axis=0)
    train_protein_profiles = np.unique(X[:, 512:], axis=0).astype(np.float32)
    bundle = {
        "model": model,
        "dataset": "davis",
        "affinity_scale": "pKd (calculated from nM)",
        "feature_spec": FEATURE_SPEC,
        "feature_names": [f"morgan_bit_{i}" for i in range(512)] + [f"aa_fraction_{aa}" for aa in AA] + ["normalized_log_sequence_length"],
        "train_fingerprints": train_fingerprints,
        "train_protein_profiles": train_protein_profiles,
        "fp_bits": 512,
        "conformal_q90": conformal_q90,
        "uncertainty_calibration": uncertainty,
        "model_parameters": PARAMETERS,
        "metadata": {
            "trained_on": "data/processed/davis_clean.csv",
            "split": "random split train + validation; random test not used for fitting or calibration",
            "training_rows": len(train_rows),
            "training_unique_compounds": int(train_rows["smiles"].nunique()),
            "training_unique_targets": int(train_rows["target_id"].nunique()),
            "test_metrics": model_metrics,
            "cold_protein_per_drug_ci": marginal["cold_protein_per_drug_ci"],
            "cold_protein_ci_margin": model_metrics["cold_protein"]["concordance_index"] - marginal["cold_protein_per_drug_ci"],
        },
    }
    # Calculate applicability thresholds without touching the legacy bundle.
    thresholds = _domain_thresholds(bundle, persist=False)
    bundle["domain_thresholds"] = thresholds

    fd, temp_model = tempfile.mkstemp(prefix=".davis_served_", suffix=".joblib", dir=MODEL_DIR)
    os.close(fd)
    try:
        joblib.dump(bundle, temp_model, compress=3)
        with open(temp_model, "rb+") as handle:
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_model, MODEL_PATH)
    finally:
        if os.path.exists(temp_model):
            os.unlink(temp_model)

    metrics_payload = {
        "model": "RandomForestRegressor",
        "model_file": MODEL_PATH.name,
        "model_parameters": PARAMETERS,
        "feature_spec": FEATURE_SPEC,
        "training": bundle["metadata"],
        "uncertainty_calibration": uncertainty,
        "domain_thresholds": thresholds,
        "test_metrics": model_metrics,
    }
    atomic_json(METRICS_PATH, metrics_payload)
    print(f"Saved {MODEL_PATH.relative_to(ROOT)}", flush=True)
    print(f"Saved {METRICS_PATH.relative_to(ROOT)}", flush=True)
    print(json.dumps(metrics_payload, indent=2, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
