"""Run mean and Morgan/protein-k-mer Ridge baselines on Davis splits."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import Ridge

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.metrics import concordance_index, regression_metrics

DATA_PATH = ROOT / "data/processed/davis_clean.csv"
SPLITS_PATH = ROOT / "data/processed/splits.json"
JSON_PATH = ROOT / "reports/baseline_results.json"
MARKDOWN_PATH = ROOT / "reports/baseline_results.md"
REQUIRED_COLUMNS = ["drug_id", "smiles", "target_id", "sequence", "y", "is_fill"]
SPLIT_NAMES = ("random", "cold_protein", "cold_drug")
BASELINE_NAMES = ("B1 global mean", "B2 per-target mean", "B3 per-drug mean", "B4 Morgan + protein 3-mer Ridge")


def _split_rows(split: dict[str, Any], row_count: int) -> dict[str, list[int]]:
    """Read index lists from either the current wrapped schema or a direct schema."""
    rows = split.get("rows", split)
    result: dict[str, list[int]] = {}
    for part in ("train", "validation", "test"):
        values = rows.get(part)
        if not isinstance(values, list) or (values and not isinstance(values[0], int)):
            raise ValueError(f"Split {part!r} must be a list of zero-based row indices")
        if any(index < 0 or index >= row_count for index in values):
            raise ValueError(f"Split {part!r} contains an out-of-range row index")
        result[part] = values
    return result


def _print_split_structure(split_data: dict[str, Any]) -> None:
    print("splits.json structure (before loading or fitting models):")
    print(f"  top-level keys: {list(split_data.keys())}")
    print(f"  split keys: {list(split_data.get('splits', {}).keys())}")
    for name, split in split_data["splits"].items():
        rows = split.get("rows", split)
        print(f"  {name}: keys={list(split.keys())}; row lists={{{', '.join(f'{part}: {len(rows.get(part, []))}' for part in ('train', 'validation', 'test'))}}}")
        for part in ("train", "validation", "test"):
            values = rows.get(part, [])
            print(f"    {part}: list[int], first indices={values[:5]}")


def _fingerprint_matrix(smiles: pd.Series, generator) -> csr_matrix:
    rows: list[int] = []
    cols: list[int] = []
    for row, text in enumerate(smiles.astype(str)):
        mol = Chem.MolFromSmiles(text)
        if mol is None:
            raise ValueError(f"Invalid SMILES at feature row {row}: {text}")
        fp = generator.GetFingerprint(mol)
        bits = np.zeros((2048,), dtype=np.uint8)
        DataStructs.ConvertToNumpyArray(fp, bits)
        on_bits = np.flatnonzero(bits)
        rows.extend([row] * int(on_bits.size))
        cols.extend(on_bits.tolist())
    values = np.ones(len(rows), dtype=np.float32)
    return csr_matrix((values, (rows, cols)), shape=(len(smiles), 2048), dtype=np.float32)


def _build_ridge_features(train: pd.DataFrame, valid: pd.DataFrame, test: pd.DataFrame):
    generator = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    # The Morgan fingerprint has a fixed, chemistry-defined bit space; no vocabulary is
    # learned. Protein hashing is fitted/called on training sequences only before transforms.
    protein_vectorizer = HashingVectorizer(
        analyzer="char", ngram_range=(3, 3), n_features=1024,
        alternate_sign=False, norm=None, binary=False, lowercase=False,
    )
    protein_vectorizer.fit(train["sequence"].astype(str))

    matrices = []
    for part in (train, valid, test):
        drug = _fingerprint_matrix(part["smiles"], generator)
        protein = protein_vectorizer.transform(part["sequence"].astype(str)).tocsr().astype(np.float32)
        matrices.append(hstack((drug, protein), format="csr", dtype=np.float32))
    return matrices


def _score_row(baseline: str, split: str, y_true, y_pred) -> dict[str, Any]:
    metrics = regression_metrics(y_true, y_pred)
    return {
        "baseline": baseline,
        "split": split,
        "n_test": int(len(y_true)),
        **{key: (value if np.isfinite(value) else None) for key, value in metrics.items()},
    }


def _write_reports(results: list[dict[str, Any]]) -> None:
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "dataset": str(DATA_PATH.relative_to(ROOT)).replace("\\", "/"),
        "splits": str(SPLITS_PATH.relative_to(ROOT)).replace("\\", "/"),
        "evaluation": "train-only fitting; validation and test are prediction/evaluation only; reported metrics use test rows",
        "results": results,
    }
    JSON_PATH.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    lines = [
        "# Davis baseline results",
        "",
        "All models were fit using only each split's training rows. Validation rows were predicted but not used for fitting or hyperparameter selection. Metrics below are computed on test labels only.",
        "",
        "| Baseline | Split | Test rows | MSE | RMSE | CI | Pearson | Spearman |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in results:
        values = [row[key] for key in ("mse", "rmse", "concordance_index", "pearson", "spearman")]
        formatted = ["N/A" if value is None or not np.isfinite(value) else f"{value:.6f}" for value in values]
        lines.append(f"| {row['baseline']} | {row['split']} | {row['n_test']} | " + " | ".join(formatted) + " |")
    lines.extend([
        "",
        "CI is the concordance index; pairs tied on true affinity are skipped, and prediction ties receive half credit. Correlation is N/A for a constant predictor.",
        "",
    ])
    MARKDOWN_PATH.write_text("\n".join(lines), encoding="utf-8")


def run() -> list[dict[str, Any]]:
    split_data = json.loads(SPLITS_PATH.read_text(encoding="utf-8"))
    _print_split_structure(split_data)
    frame = pd.read_csv(DATA_PATH)
    missing = set(REQUIRED_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Dataset is missing columns: {sorted(missing)}")
    if split_data.get("row_count", len(frame)) != len(frame):
        raise ValueError("splits.json row_count does not match the cleaned Davis CSV")

    results: list[dict[str, Any]] = []
    generator = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    for split_name in SPLIT_NAMES:
        indexes = _split_rows(split_data["splits"][split_name], len(frame))
        train = frame.iloc[indexes["train"]][["drug_id", "smiles", "target_id", "sequence", "y"]].copy()
        valid = frame.iloc[indexes["validation"]][["drug_id", "smiles", "target_id", "sequence"]].copy()
        test = frame.iloc[indexes["test"]][["drug_id", "smiles", "target_id", "sequence"]].copy()
        # Test outcomes are accessed only after each predictor has generated predictions.
        print(f"\n{split_name}: train={len(train)}, validation={len(valid)}, test={len(test)}")

        y_train = train["y"].to_numpy(dtype=float)
        global_mean = float(np.mean(y_train))
        predictions: dict[str, np.ndarray] = {
            "B1 global mean": np.full(len(test), global_mean, dtype=float),
        }
        valid_predictions: dict[str, np.ndarray] = {
            "B1 global mean": np.full(len(valid), global_mean, dtype=float),
        }

        target_means = train.groupby("target_id", sort=False)["y"].mean()
        target_fallback = test["target_id"].map(target_means).isna()
        if split_name == "cold_protein":
            assert bool(target_fallback.all()), "cold_protein B2 must fall back globally for every test row"
            print("SANITY cold_protein B2: all test targets unseen in train; global fallback asserted")
        predictions["B2 per-target mean"] = test["target_id"].map(target_means).fillna(global_mean).to_numpy(dtype=float)
        valid_predictions["B2 per-target mean"] = valid["target_id"].map(target_means).fillna(global_mean).to_numpy(dtype=float)

        drug_means = train.groupby("drug_id", sort=False)["y"].mean()
        predictions["B3 per-drug mean"] = test["drug_id"].map(drug_means).fillna(global_mean).to_numpy(dtype=float)
        valid_predictions["B3 per-drug mean"] = valid["drug_id"].map(drug_means).fillna(global_mean).to_numpy(dtype=float)

        feature_train, feature_valid, feature_test = _build_ridge_features(train, valid, test)
        ridge = Ridge(alpha=1.0, solver="lsqr")
        ridge.fit(feature_train, y_train)
        # Generate validation predictions as required; they are not used to fit/tune.
        valid_predictions["B4 Morgan + protein 3-mer Ridge"] = ridge.predict(feature_valid)
        predictions["B4 Morgan + protein 3-mer Ridge"] = ridge.predict(feature_test)
        assert set(valid_predictions) == set(BASELINE_NAMES)

        # Test Y is first accessed here, strictly for scoring and sanity checks.
        y_test = frame.iloc[indexes["test"]]["y"].to_numpy(dtype=float)
        for baseline in BASELINE_NAMES:
            result = _score_row(baseline, split_name, y_test, predictions[baseline])
            results.append(result)
            fmt = lambda value: "N/A" if value is None else f"{value:.6f}"
            print(
                f"RESULT {baseline} | {split_name} | n_test={result['n_test']} | "
                f"MSE={fmt(result['mse'])} RMSE={fmt(result['rmse'])} "
                f"CI={fmt(result['concordance_index'])} "
                f"Pearson={fmt(result['pearson'])} Spearman={fmt(result['spearman'])}"
            )

        if split_name == "random":
            variance = float(np.var(y_test, ddof=0))
            test_mean = float(np.mean(y_test))
            global_mse = next(row["mse"] for row in results if row["baseline"] == "B1 global mean" and row["split"] == split_name)
            if np.isclose(global_mse, variance, rtol=1e-10, atol=1e-10):
                print(f"SANITY random global-mean MSE={global_mse:.12f}; test variance={variance:.12f}; PASS")
            else:
                print(
                    f"SANITY random global-mean MSE={global_mse:.12f}; test variance={variance:.12f}; "
                    f"FAIL (train-only mean={global_mean:.12f}, test mean={test_mean:.12f}; "
                    "equality requires matching means and using test mean for fitting would leak test labels)"
                )
                expected_mse = variance + (test_mean - global_mean) ** 2
                assert np.isclose(global_mse, expected_mse, rtol=1e-10, atol=1e-10)
                print(f"SANITY random train-mean decomposition={expected_mse:.12f}; PASS")
        constant_ci = concordance_index(y_test, predictions["B1 global mean"])
        assert np.isclose(constant_ci, 0.5), constant_ci
        print(f"SANITY {split_name} constant-predictor CI={constant_ci:.6f}; PASS")

    _write_reports(results)
    print(f"\nWrote {MARKDOWN_PATH.relative_to(ROOT)}")
    print(f"Wrote {JSON_PATH.relative_to(ROOT)}")
    return results


if __name__ == "__main__":
    run()
