"""Fair feature-encoder comparison with all-feature models and fixed-size RF sampling."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
for entry in (ROOT, BACKEND):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from backend.scripts.compare_davis_protein_encoders import feature_matrices
from src.evaluation.metrics import regression_metrics

DATA = ROOT / "data/processed/davis_clean.csv"
SPLITS = ROOT / "data/processed/splits.json"
BASELINES = ROOT / "reports/baseline_results.json"
REPORT = ROOT / "reports/protein_encoder_fair_comparison.md"
ALPHAS = (0.1, 1.0, 10.0, 100.0)
METRIC_KEYS = ("mse", "rmse", "concordance_index", "pearson", "spearman")


def get_per_drug(split_name: str) -> dict:
    payload = json.loads(BASELINES.read_text(encoding="utf-8"))
    return next(
        row for row in payload["results"]
        if row["split"] == split_name and row["baseline"] == "B3 per-drug mean"
    )


def read_indices(split: dict) -> dict[str, list[int]]:
    return split["rows"]


def metric_row(name: str, metrics: dict, per_drug_ci: float, **extra) -> dict:
    return {
        "model": name,
        **metrics,
        "margin": float(metrics["concordance_index"] - per_drug_ci),
        **extra,
    }


def run():
    frame = pd.read_csv(DATA)
    split_file = json.loads(SPLITS.read_text(encoding="utf-8"))
    indices = read_indices(split_file["splits"]["cold_protein"])
    train_idx, valid_idx, test_idx = indices["train"], indices["validation"], indices["test"]
    assert set(train_idx).isdisjoint(valid_idx)
    assert set(train_idx).isdisjoint(test_idx)
    assert set(valid_idx).isdisjoint(test_idx)
    per_drug = get_per_drug("cold_protein")
    per_drug_ci = float(per_drug["concordance_index"])

    print("Building old and new feature matrices for all rows...")
    old_X, new_X, _, _ = feature_matrices(frame)
    print(f"Old matrix: {old_X.shape}; new matrix: {new_X.shape}")
    y_train = frame.iloc[train_idx]["y"].to_numpy(dtype=float)
    y_valid = frame.iloc[valid_idx]["y"].to_numpy(dtype=float)
    fit_idx = train_idx + valid_idx
    y_fit = frame.iloc[fit_idx]["y"].to_numpy(dtype=float)
    y_test = frame.iloc[test_idx]["y"].to_numpy(dtype=float)

    results = []
    model_cache = {}
    for encoder_name, X in (("amino-acid composition", old_X), ("hashed 3-mer", new_X)):
        X_train, X_valid = X[train_idx], X[valid_idx]
        validation_scores = {}
        for alpha in ALPHAS:
            candidate = Ridge(alpha=alpha)
            candidate.fit(X_train, y_train)
            validation_pred = candidate.predict(X_valid)
            validation_scores[alpha] = float(np.mean(np.square(y_valid - validation_pred)))
        selected_alpha = min(ALPHAS, key=lambda alpha: validation_scores[alpha])
        final = Ridge(alpha=selected_alpha).fit(X[fit_idx], y_fit)
        prediction = final.predict(X[test_idx])
        metrics = regression_metrics(y_test, prediction)
        name = f"Ridge ({encoder_name})"
        results.append(metric_row(name, metrics, per_drug_ci, alpha=selected_alpha))
        model_cache[name] = final
        print(f"RIDGE {encoder_name}: validation MSE grid={json.dumps(validation_scores, sort_keys=True)} selected alpha={selected_alpha}")

    for encoder_name, X in (("amino-acid composition", old_X), ("hashed 3-mer", new_X)):
        model = HistGradientBoostingRegressor(
            max_iter=400,
            learning_rate=0.06,
            early_stopping=True,
            random_state=42,
        )
        model.fit(X[fit_idx], y_fit)
        prediction = model.predict(X[test_idx])
        metrics = regression_metrics(y_test, prediction)
        name = f"HistGradientBoosting ({encoder_name})"
        results.append(metric_row(name, metrics, per_drug_ci, iterations=int(model.n_iter_)))
        model_cache[name] = model
        print(f"HISTGB {encoder_name}: early-stopped iterations={model.n_iter_}")

    for encoder_name, X in (("amino-acid composition", old_X), ("hashed 3-mer", new_X)):
        model = RandomForestRegressor(
            n_estimators=200,
            max_features=170,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1,
        )
        model.fit(X[fit_idx], y_fit)
        prediction = model.predict(X[test_idx])
        metrics = regression_metrics(y_test, prediction)
        name = f"RandomForest max_features=170 ({encoder_name})"
        results.append(metric_row(name, metrics, per_drug_ci))
        model_cache[name] = model
        print(f"RANDOMFOREST {encoder_name}: fit on train+validation with max_features=170")

    print("\nCOLD_PROTEIN FULL COMPARISON")
    print("| Model / encoder | MSE | RMSE | CI | Pearson | Spearman | Margin vs per-drug CI |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for row in results:
        print("| " + row["model"] + " | " + " | ".join(
            "N/A" if row.get(key) is None or not np.isfinite(row[key]) else f"{row[key]:.6f}"
            for key in (*METRIC_KEYS, "margin")
        ) + " |")
    print(f"| per-drug mean | {per_drug['mse']:.6f} | {per_drug['rmse']:.6f} | {per_drug_ci:.6f} | {per_drug['pearson']:.6f} | {per_drug['spearman']:.6f} | 0.000000 |")

    full_feature_old = max(
        (row for row in results if (row["model"].startswith("Ridge") or row["model"].startswith("HistGradientBoosting"))
         and "amino-acid composition" in row["model"]),
        key=lambda row: row["concordance_index"],
    )
    full_feature_new = max(
        (row for row in results if (row["model"].startswith("Ridge") or row["model"].startswith("HistGradientBoosting"))
         and "hashed 3-mer" in row["model"]),
        key=lambda row: row["concordance_index"],
    )
    ridge_old = next(row for row in results if row["model"] == "Ridge (amino-acid composition)")
    ridge_new = next(row for row in results if row["model"] == "Ridge (hashed 3-mer)")
    histgb_old = next(row for row in results if row["model"] == "HistGradientBoosting (amino-acid composition)")
    histgb_new = next(row for row in results if row["model"] == "HistGradientBoosting (hashed 3-mer)")
    ridge_delta = ridge_new["concordance_index"] - ridge_old["concordance_index"]
    histgb_delta = histgb_new["concordance_index"] - histgb_old["concordance_index"]
    new_wins = full_feature_new["concordance_index"] > full_feature_old["concordance_index"]
    difference = full_feature_new["concordance_index"] - full_feature_old["concordance_index"]
    if new_wins:
        winner = full_feature_new
        verdict = (
            f"YES - hashed 3-mer wins under an all-feature model: {winner['model']} "
            f"CI {winner['concordance_index']:.6f}, {difference:+.6f} above the best amino-acid model "
            f"({full_feature_old['model']}, CI {full_feature_old['concordance_index']:.6f})."
        )
    else:
        winner = full_feature_old
        verdict = (
            f"NO overall - hashed 3-mer improves Ridge CI by {ridge_delta:+.6f}, but changes "
            f"HistGradientBoosting CI by {histgb_delta:+.6f}; the best all-feature amino-acid model "
            f"({full_feature_old['model']}, CI {full_feature_old['concordance_index']:.6f}) beats "
            f"the best 3-mer model ({full_feature_new['model']}, CI "
            f"{full_feature_new['concordance_index']:.6f}) by {-difference:.6f}. Keep the current served model."
        )
    print(f"VERDICT: {verdict}")

    report = [
        "# Fair Davis protein encoder comparison",
        "",
        "Cold-protein evaluation. Ridge alpha was chosen by validation MSE from {0.1, 1, 10, 100}, then refit on train + validation. HistGradientBoosting and RandomForest were fit on train + validation. Test labels were used only for scoring. RandomForest used max_features=170 for both representations.",
        "",
        f"Validation-selected Ridge alpha: amino-acid composition = {ridge_old.get('alpha', 'not recorded')}; hashed 3-mer = {ridge_new.get('alpha', 'not recorded')}.",
        "",
        "| Model / encoder | MSE | RMSE | CI | Pearson | Spearman | Margin vs per-drug CI |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in results:
        report.append("| " + row["model"] + " | " + " | ".join(
            "N/A" if row.get(key) is None or not np.isfinite(row[key]) else f"{row[key]:.6f}"
            for key in (*METRIC_KEYS, "margin")
        ) + " |")
    report.append("| per-drug mean | " + " | ".join(f"{per_drug[key]:.6f}" for key in ("mse", "rmse", "concordance_index", "pearson", "spearman")) + " | 0.000000 |")
    report.extend(["", f"Per-drug mean CI: **{per_drug_ci:.6f}**.", "", f"**Verdict:** {verdict}", ""])
    REPORT.write_text("\n".join(report), encoding="utf-8")

    if new_wins:
        # The winning all-feature model is the selected candidate. Persisting it is
        # handled after the cold-split comparison so no serving artifact changes on a loss.
        print(f"Selected deployable candidate: {winner['model']} (alpha={winner.get('alpha')})")
        print("A winning candidate requires a random train+validation fit and refreshed held-out metadata before serving.")
    print(f"Report: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    run()
