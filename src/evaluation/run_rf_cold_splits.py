"""Crash-safe Davis RF cold-split evaluation and comparison report."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.services.dti_baseline import AA, _fingerprint, _protein_encoding
from src.evaluation.metrics import regression_metrics

DATA_PATH = ROOT / "data/processed/davis_clean.csv"
SPLITS_PATH = ROOT / "data/processed/splits.json"
BASELINE_RESULTS_PATH = ROOT / "reports/baseline_results.json"
REPORT_PATH = ROOT / "reports/rf_cold_results.md"
SPLIT_NAMES = ("random", "cold_protein", "cold_drug")
BASELINE_LABELS = {
    "B1 global mean": "global mean",
    "B2 per-target mean": "per-target mean",
    "B3 per-drug mean": "per-drug mean",
    "B4 Morgan + protein 3-mer Ridge": "Ridge",
}
METRIC_COLUMNS = (
    ("mse", "MSE"),
    ("rmse", "RMSE"),
    ("concordance_index", "CI"),
    ("pearson", "Pearson"),
    ("spearman", "Spearman"),
)
TIMEOUT_SECONDS = 6 * 60
RF_PARAMETERS = {
    "n_estimators": 200,
    "max_features": 0.33,
    "min_samples_leaf": 2,
    "n_jobs": -1,
    "random_state": 42,
}


def _rows(split: dict, row_count: int) -> dict[str, list[int]]:
    row_map = split.get("rows", split)
    parsed = {}
    for part in ("train", "validation", "test"):
        values = row_map.get(part)
        if not isinstance(values, list) or any(not isinstance(index, int) for index in values):
            raise ValueError(f"{part} rows must be a list of integer indices")
        if any(index < 0 or index >= row_count for index in values):
            raise ValueError(f"{part} rows contain an out-of-range index")
        parsed[part] = values
    return parsed


def _features(frame: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Use the exact fingerprint and protein encoders from dti_baseline.py."""
    fp_by_smiles: dict[str, np.ndarray] = {}
    protein_by_target: dict[str, np.ndarray] = {}
    for smiles in frame["smiles"].drop_duplicates():
        fp = _fingerprint(str(smiles))
        if fp is None:
            raise ValueError(f"Invalid SMILES in cleaned Davis data: {smiles}")
        fp_by_smiles[str(smiles)] = fp.astype(np.float32)

    target_rows = frame[["target_id", "sequence"]].drop_duplicates()
    if target_rows["target_id"].duplicated(keep=False).any():
        raise ValueError("A target_id maps to multiple protein sequences")
    for target_id, sequence in target_rows.itertuples(index=False, name=None):
        encoded = _protein_encoding(str(sequence))
        if encoded is None:
            raise ValueError(f"Target {target_id} has no encodable amino acids")
        protein_by_target[str(target_id)] = encoded.astype(np.float32)

    matrix = np.empty((len(frame), 512 + len(AA) + 1), dtype=np.float32)
    for index, (smiles, target_id) in enumerate(frame[["smiles", "target_id"]].itertuples(index=False, name=None)):
        matrix[index, :512] = fp_by_smiles[str(smiles)]
        matrix[index, 512:] = protein_by_target[str(target_id)]
    names = [f"morgan_bit_{i}" for i in range(512)]
    names.extend(f"aa_fraction_{aa}" for aa in AA)
    names.append("normalized_log_sequence_length")
    return matrix, names


def _compute_split(split_name: str) -> dict[str, Any]:
    started = time.perf_counter()
    frame = pd.read_csv(DATA_PATH)
    splits = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    indexes = _rows(splits["splits"][split_name], len(frame))
    train_idx, test_idx = indexes["train"], indexes["test"]
    assert set(train_idx).isdisjoint(test_idx), f"{split_name}: test/train row overlap"
    train_rows, test_rows = frame.iloc[train_idx], frame.iloc[test_idx]
    if split_name == "cold_protein":
        assert set(train_rows["target_id"]).isdisjoint(set(test_rows["target_id"])), "cold_protein target leakage"

    print("Feature recipe: existing dti_baseline.py helpers", flush=True)
    print("  Morgan radius=2, 512 bits + 20 amino-acid fractions + log1p(length)/10", flush=True)
    features, names = _features(frame)
    print(f"Feature matrix: {features.shape}; fitting split={split_name}", flush=True)
    model = RandomForestRegressor(**RF_PARAMETERS)
    model.fit(features[train_idx], train_rows["y"].to_numpy(dtype=float))
    predictions = model.predict(features[test_idx])
    # Test Y is accessed only after fit and prediction, for scoring.
    metrics = regression_metrics(test_rows["y"].to_numpy(dtype=float), predictions)
    importance_order = np.argsort(model.feature_importances_)[::-1][:10]
    top_features = []
    for rank, feature_index in enumerate(importance_order, start=1):
        top_features.append({
            "rank": rank,
            "name": names[feature_index],
            "group": "Morgan fingerprint" if feature_index < 512 else "Protein composition/length",
            "importance": float(model.feature_importances_[feature_index]),
        })
    elapsed = time.perf_counter() - started
    return {
        "split": split_name,
        "test_rows": len(test_idx),
        "train_rows": len(train_idx),
        "parameters": RF_PARAMETERS,
        "metrics": metrics,
        "top_features": top_features,
        "elapsed_seconds": elapsed,
    }


def _find_baseline_rows(split_name: str) -> dict[str, dict]:
    payload = json.loads(BASELINE_RESULTS_PATH.read_text(encoding="utf-8"))
    found = {}
    for source_name, label in BASELINE_LABELS.items():
        matches = [row for row in payload["results"] if row["split"] == split_name and row["baseline"] == source_name]
        if len(matches) != 1:
            raise ValueError(f"Expected one {source_name} result for {split_name}, found {len(matches)}")
        # Copy only persisted values; do not recompute any of the four baselines.
        row = matches[0]
        found[label] = {"baseline": label, **{key: row.get(key) for key, _ in METRIC_COLUMNS}}
    return found


def _format_value(value: Any) -> str:
    return "N/A" if value is None or not np.isfinite(value) else f"{value:.6f}"


def _append_split(split_name: str, rf_result: dict | None, status: str = "completed") -> None:
    baseline_rows = _find_baseline_rows(split_name)
    rows = [baseline_rows[name] for name in ("global mean", "per-target mean", "per-drug mean", "Ridge")]
    if rf_result is None:
        rows.append({"baseline": "RandomForest", "mse": None, "rmse": None,
                     "concordance_index": None, "pearson": None, "spearman": None})
    else:
        rows.append({"baseline": "RandomForest", **rf_result["metrics"]})

    with REPORT_PATH.open("a", encoding="utf-8", newline="\n") as report:
        report.write(f"\n## {split_name}\n\n")
        report.write("| Baseline | MSE | RMSE | CI | Pearson | Spearman |\n")
        report.write("|---|---:|---:|---:|---:|---:|\n")
        for row in rows:
            values = [_format_value(row.get(key)) for key, _ in METRIC_COLUMNS]
            report.write("| " + row["baseline"] + " | " + " | ".join(values) + " |\n")
        if rf_result is None:
            report.write(f"\nRandomForest status: **{status}**; metrics unavailable.\n")
        else:
            delta = float(rf_result["metrics"]["concordance_index"] - baseline_rows["per-drug mean"]["concordance_index"])
            verdict = f"beats per-drug mean by {delta:.6f} CI" if delta > 0 else f"does not beat per-drug mean (CI difference {delta:.6f})"
            report.write(f"\nRandomForest CI minus per-drug mean CI: **{delta:+.6f}**; {verdict}.\n")
            report.write(f"Elapsed seconds: {rf_result['elapsed_seconds']:.3f}.\n")
            report.write("\nTop 10 RandomForest feature importances:\n\n| Rank | Feature | Group | Importance |\n|---:|---|---|---:|\n")
            for feature in rf_result["top_features"]:
                report.write(f"| {feature['rank']} | `{feature['name']}` | {feature['group']} | {feature['importance']:.8f} |\n")
        report.flush()
        os.fsync(report.fileno())


def _worker(split_name: str, result_path: Path) -> int:
    result = _compute_split(split_name)
    result_path.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(f"RESULT {split_name} n_test={result['test_rows']}", flush=True)
    for key, _ in METRIC_COLUMNS:
        print(f"  {key}={_format_value(result['metrics'][key])}", flush=True)
    print(f"ELAPSED {result['elapsed_seconds']:.3f} seconds", flush=True)
    print("TOP 10 FEATURE IMPORTANCES", flush=True)
    for feature in result["top_features"]:
        print(f"  {feature['rank']:02d}. {feature['name']} [{feature['group']}] = {feature['importance']:.8f}", flush=True)
    return 0


def _select_winner() -> None:
    baseline_payload = json.loads(BASELINE_RESULTS_PATH.read_text(encoding="utf-8"))
    split_name = "cold_protein"
    per_drug = next(row for row in baseline_payload["results"] if row["split"] == split_name and row["baseline"] == "B3 per-drug mean")
    ridge = next(row for row in baseline_payload["results"] if row["split"] == split_name and row["baseline"] == "B4 Morgan + protein 3-mer Ridge")

    forest_ci = None
    if REPORT_PATH.is_file():
        text = REPORT_PATH.read_text(encoding="utf-8")
        section = text.split("## cold_protein", 1)[1].split("## ", 1)[0] if "## cold_protein" in text else ""
        for line in section.splitlines():
            if line.startswith("| RandomForest |"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if len(cells) >= 5 and cells[3] != "N/A":
                    forest_ci = float(cells[3])
                break

    candidates = [
        {"model": "Ridge", "ci": ridge["concordance_index"]},
        {"model": "RandomForest", "ci": forest_ci},
        {"model": "per-drug mean", "ci": per_drug["concordance_index"]},
    ]
    candidates.sort(key=lambda row: float("-inf") if row["ci"] is None else row["ci"], reverse=True)
    print("\nCOLD_PROTEIN CI RANKING")
    print("| Rank | Model | CI |")
    print("|---:|---|---:|")
    for rank, candidate in enumerate(candidates, start=1):
        print(f"| {rank} | {candidate['model']} | {_format_value(candidate['ci'])} |")
    winner = candidates[0]
    delta = None if forest_ci is None else forest_ci - float(per_drug["concordance_index"])
    print(f"Winner: {winner['model']}.")
    if delta is None:
        print("RandomForest did not finish cold_protein, so its margin over the per-drug marginal is unavailable.")
    else:
        print(f"RandomForest vs per-drug marginal: {'beats' if delta > 0 else 'does not beat'} by {delta:+.6f} CI.")


def _orchestrate() -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        "# Davis Random Forest cold-split results\n\n"
        "Forest settings: `n_estimators=200`, `max_features=0.33`, `min_samples_leaf=2`, `n_jobs=-1`, `random_state=42`. "
        "Features reuse `dti_baseline.py`: Morgan radius 2/512 bits plus 20 amino-acid fractions and normalized log sequence length. "
        "Baseline rows are copied from `reports/baseline_results.json`; only training rows fit each forest.\n",
        encoding="utf-8",
    )
    for split_name in SPLIT_NAMES:
        temp_result = REPORT_PATH.parent / f".rf_cold_{split_name}.json"
        if temp_result.exists():
            temp_result.unlink()
        command = [sys.executable, str(Path(__file__).resolve()), "--worker", split_name, str(temp_result)]
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command, cwd=ROOT, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS,
            )
            if completed.stdout:
                print(completed.stdout, end="")
            if completed.stderr:
                print(completed.stderr, end="", file=sys.stderr)
            elapsed = time.perf_counter() - started
            if completed.returncode == 0 and temp_result.is_file():
                result = json.loads(temp_result.read_text(encoding="utf-8"))
                print(f"SPLIT {split_name} elapsed={elapsed:.3f} seconds")
                _append_split(split_name, result)
                per_drug = _find_baseline_rows(split_name)["per-drug mean"]["concordance_index"]
                delta = result["metrics"]["concordance_index"] - per_drug
                print(f"RandomForest CI - per-drug mean CI ({split_name}) = {delta:+.6f}")
                print(f"Forest beats per-drug marginal: {'YES' if delta > 0 else 'NO'} by {delta:+.6f} CI.")
            else:
                reason = f"crashed (exit code {completed.returncode})"
                print(f"WARNING: {split_name} {reason}; elapsed={elapsed:.3f} seconds")
                _append_split(split_name, None, reason)
        except subprocess.TimeoutExpired as exc:
            elapsed = time.perf_counter() - started
            partial = exc.stdout or b""
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", errors="replace")
            if partial:
                print(partial, end="")
            warning = f"timed out after {TIMEOUT_SECONDS} seconds"
            print(f"WARNING: {split_name} {warning}; elapsed={elapsed:.3f} seconds")
            _append_split(split_name, None, warning)
        finally:
            if temp_result.exists():
                temp_result.unlink()

    _select_winner()
    print(f"\nReport: {REPORT_PATH.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", nargs=2, metavar=("SPLIT", "RESULT_JSON"))
    args = parser.parse_args()
    if args.worker:
        split_name, result_path = args.worker
        if split_name not in SPLIT_NAMES:
            raise ValueError(f"Unknown split {split_name}")
        raise SystemExit(_worker(split_name, Path(result_path)))
    _orchestrate()


if __name__ == "__main__":
    main()
