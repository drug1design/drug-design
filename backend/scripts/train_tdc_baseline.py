"""Train TDC DTI random-forest baselines using TDC's default published split recipe.

The data files are the official TDC Dataverse resources. Features are a 512-bit
RDKit Morgan fingerprint plus normalized target amino-acid composition and length.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator
from scipy.stats import pearsonr, spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "tdc"
MODELS = ROOT / "models" / "baseline"
SEED = 42
FRAC = (0.7, 0.1, 0.2)
FP_BITS = 512
AA = "ACDEFGHIKLMNPQRSTVWY"
GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=FP_BITS)
DATASETS = {
    "davis": {"label": "DAVIS", "file": "davis.tab", "dataverse_file_id": 5219748, "scale": "pKd (calculated from nM)"},
    "kiba": {"label": "KIBA", "file": "kiba.tab", "dataverse_file_id": 5255037, "scale": "KIBA score"},
    "bindingdb_kd": {"label": "BindingDB_Kd", "file": "bindingdb_kd.tab", "dataverse_file_id": 4291555, "scale": "pKd (calculated from nM)"},
}


def load_split(path: Path):
    df = pd.read_csv(path, sep="\t").drop_duplicates().reset_index(drop=True)
    required = {"ID1", "X1", "ID2", "X2", "Y"}
    if not required.issubset(df.columns):
        raise ValueError(f"Unexpected TDC file schema: {df.columns.tolist()}")
    # Mirrors TDC create_fold(df, seed=42, frac=[0.7, 0.1, 0.2]) exactly.
    test = df.sample(frac=FRAC[2], replace=False, random_state=SEED)
    train_val = df[~df.index.isin(test.index)]
    valid = train_val.sample(frac=FRAC[1] / (1 - FRAC[2]), replace=False, random_state=1)
    train = train_val[~train_val.index.isin(valid.index)]
    return {"train": train.reset_index(drop=True), "valid": valid.reset_index(drop=True), "test": test.reset_index(drop=True)}


def fingerprint(smiles: str):
    mol = Chem.MolFromSmiles(str(smiles))
    if mol is None:
        return None
    fp = GENERATOR.GetFingerprint(mol)
    arr = np.zeros((FP_BITS,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(fp, arr)
    return arr


def protein_encoding(sequence: str):
    seq = "".join(ch for ch in str(sequence).upper() if ch in AA)
    if not seq:
        return None
    counts = np.fromiter((seq.count(aa) for aa in AA), dtype=np.float32)
    counts /= max(1, len(seq))
    return np.concatenate((counts, np.array([math.log1p(len(seq)) / 10], dtype=np.float32)))


def feature_row(smiles, sequence, cache):
    key = (str(smiles), str(sequence))
    if key not in cache:
        fp = fingerprint(key[0])
        protein = protein_encoding(key[1])
        cache[key] = None if fp is None or protein is None else np.concatenate((fp.astype(np.float32), protein))
    return cache[key]


def matrix(frame, cache, scale):
    valid_rows, xs, ys = [], [], []
    for row in frame.itertuples(index=False):
        y = float(row.Y)
        if not math.isfinite(y) or y <= 0:
            continue
        x = feature_row(row.X1, row.X2, cache)
        if x is None:
            continue
        if scale == "pKd (calculated from nM)":
            y = 9.0 - math.log10(y)
        valid_rows.append((row.ID1, row.X1, row.ID2, row.X2, float(row.Y)))
        xs.append(x)
        ys.append(y)
    if not xs:
        return np.empty((0, FP_BITS + len(AA) + 1), np.float32), np.empty((0,), np.float32), valid_rows
    return np.asarray(xs, dtype=np.float32), np.asarray(ys, dtype=np.float32), valid_rows


def concordance_index(y_true, y_pred):
    # Exact O(n log n) concordance index; equal observed labels are excluded.
    order = np.argsort(y_pred, kind="mergesort")
    sorted_pred = np.asarray(y_pred)[order]
    ranks = np.empty(len(order), dtype=np.int64)
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and sorted_pred[end] == sorted_pred[start]:
            end += 1
        ranks[order[start:end]] = (start + end - 1) // 2
        start = end
    coords = np.asarray(y_pred)[np.argsort(np.asarray(y_pred), kind="mergesort")]
    # Fenwick tree counts prior predictions smaller/equal than current prediction.
    idx = np.searchsorted(coords, y_pred, side="left") + 1
    tree = np.zeros(len(coords) + 2, dtype=np.int64)
    def add(i):
        while i < len(tree):
            tree[i] += 1
            i += i & -i
    def prefix(i):
        total = 0
        while i:
            total += tree[i]
            i -= i & -i
        return total
    grouped = np.argsort(y_true, kind="mergesort")
    concordant = comparable = 0.0
    prior = 0
    i = 0
    while i < len(grouped):
        j = i + 1
        while j < len(grouped) and y_true[grouped[j]] == y_true[grouped[i]]:
            j += 1
        for k in grouped[i:j]:
            less_equal = prefix(idx[k])
            equal_pred = prefix(idx[k]) - prefix(idx[k] - 1)
            concordant += less_equal - equal_pred + 0.5 * equal_pred
            comparable += prior
        for k in grouped[i:j]: add(idx[k])
        prior += j - i
        i = j
    return concordant / comparable if comparable else None


def metrics(y, pred):
    return {
        "rmse": float(math.sqrt(mean_squared_error(y, pred))),
        "pearson": float(pearsonr(y, pred).statistic) if len(y) > 1 else None,
        "spearman": float(spearmanr(y, pred).statistic) if len(y) > 1 else None,
        "concordance_index": concordance_index(np.asarray(y), np.asarray(pred)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=[*DATASETS, "all"], default="all")
    parser.add_argument("--trees", type=int, default=120)
    args = parser.parse_args()
    MODELS.mkdir(parents=True, exist_ok=True)
    report = {"model": "RandomForestRegressor", "model_parameters": {"n_estimators": args.trees, "max_depth": 26, "min_samples_leaf": 2, "max_features": 0.35, "random_state": SEED}, "trained_on": "2026-12-07", "tdc_source": "https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/21LKWG", "tdc_dataset_docs": "https://tdcommons.ai/multi_pred_tasks/dti/", "tdc_split_docs": "https://tdcommons.ai/functions/data_split/", "feature_spec": {"compound": f"RDKit Morgan radius=2, {FP_BITS} bits", "target": "20 amino-acid composition fractions + normalized log sequence length"}, "split": {"source": "TDC DTI get_split default random split recipe", "seed": SEED, "fractions": list(FRAC), "implementation": "TDC create_fold-compatible pandas sampling"}, "datasets": {}}
    names = list(DATASETS) if args.dataset == "all" else [args.dataset]
    for name in names:
        meta = DATASETS[name]
        path = DATA / meta["file"]
        if not path.exists():
            raise FileNotFoundError(path)
        print(f"[{name}] loading TDC data", flush=True)
        splits = load_split(path)
        cache = {}
        arrays = {key: matrix(frame, cache, meta["scale"]) for key, frame in splits.items()}
        X_train, y_train, train_rows = arrays["train"]
        X_valid, y_valid, valid_rows = arrays["valid"]
        X_test, y_test, test_rows = arrays["test"]
        if not len(y_train) or not len(y_valid) or not len(y_test):
            raise ValueError(f"Empty valid split after chemical validation for {name}")
        print(f"[{name}] fitting {len(y_train):,} rows; validation {len(y_valid):,}; test {len(y_test):,}", flush=True)
        model = RandomForestRegressor(n_estimators=args.trees, max_depth=26, min_samples_leaf=2, max_features=0.35, n_jobs=-1, random_state=SEED, bootstrap=True)
        model.fit(X_train, y_train)
        valid_mean = model.predict(X_valid)
        valid_std = np.std(np.stack([tree.predict(X_valid) for tree in model.estimators_], axis=0), axis=0)
        normalized_residual = np.abs(y_valid - valid_mean) / np.maximum(valid_std, 1e-4)
        conformal_q90 = float(np.quantile(normalized_residual, 0.90, method="higher"))
        test_pred = model.predict(X_test)
        dataset_result = {
            "dataset": meta["label"], "affinity_scale": meta["scale"],
            "dataverse_file_id": meta["dataverse_file_id"],
            "raw_data_rows": {key: int(len(splits[key])) for key in splits},
            "usable_rows": {"train": int(len(y_train)), "valid": int(len(y_valid)), "test": int(len(y_test))},
            "invalid_or_nonpositive_rows_dropped": {key: int(len(splits[key]) - len(arrays[key][1])) for key in splits},
            "test_metrics": metrics(y_test, test_pred),
            "uncertainty_calibration": {"method": "validation split-calibrated random-forest tree spread", "nominal_coverage": 0.90, "normalized_residual_quantile": conformal_q90},
            "training_unique_compounds": len({row[1] for row in train_rows}),
            "training_unique_proteins": len({row[3] for row in train_rows}),
            "data_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        # Save a deployable bundle and the training entity fingerprints used by AD checks.
        train_fps = np.unique(X_train[:, :FP_BITS].astype(np.uint8), axis=0)
        train_proteins = np.unique(X_train[:, FP_BITS:], axis=0)
        bundle = {"model": model, "dataset": name, "affinity_scale": meta["scale"], "feature_spec": report["feature_spec"], "train_fingerprints": train_fps, "train_protein_profiles": train_proteins, "fp_bits": FP_BITS, "conformal_q90": conformal_q90}
        model_path = MODELS / f"{name}_random_forest.joblib"
        joblib.dump(bundle, model_path, compress=3)
        dataset_result["model_file"] = model_path.name
        dataset_result["model_sha256"] = hashlib.sha256(model_path.read_bytes()).hexdigest()
        report["datasets"][name] = dataset_result
        (MODELS / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"[{name}] metrics={dataset_result['test_metrics']} model={model_path}", flush=True)
        del arrays, X_train, X_valid, X_test, model, bundle, train_fps, train_proteins
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
