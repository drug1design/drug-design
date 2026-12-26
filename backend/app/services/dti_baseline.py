from __future__ import annotations

import json
import hashlib
import math
import zlib
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator

from app.services import compact_forest

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "models" / "baseline"
METRICS_PATH = MODEL_DIR / "metrics.json"
AA = "ACDEFGHIKLMNPQRSTVWY"
_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=512)


def _protein_encoding(sequence: str):
    clean = "".join(char for char in str(sequence).upper() if char in AA)
    if not clean:
        return None
    counts = np.fromiter((clean.count(aa) for aa in AA), dtype=np.float32)
    counts /= len(clean)
    return np.concatenate((counts, np.array([math.log1p(len(clean)) / 10], dtype=np.float32)))


def _protein_kmer_encoding(sequence: str, n_features: int = 1024):
    """Stable hashed 3-mer counts, L2-normalized, plus normalized log length.

    The 3-mer vector is hashed with CRC32 so feature indices are reproducible across
    Python processes and versions. Nonstandard residues are omitted, matching the
    existing sequence encoder's treatment of characters outside the 20 amino acids.
    """
    clean = "".join(char for char in str(sequence).upper() if char in AA)
    if not clean:
        return None
    counts = np.zeros(n_features, dtype=np.float32)
    for index in range(max(0, len(clean) - 2)):
        kmer = clean[index:index + 3].encode("ascii")
        bucket = zlib.crc32(kmer) % n_features
        counts[bucket] += 1.0
    norm = float(np.linalg.norm(counts))
    if norm:
        counts /= norm
    length = np.array([math.log1p(len(clean)) / 10], dtype=np.float32)
    return np.concatenate((counts, length))


def _fingerprint(smiles: str):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    arr = np.zeros((512,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(_GENERATOR.GetFingerprint(mol), arr)
    return arr


def _max_tanimoto(query: np.ndarray, training: np.ndarray) -> float:
    q = query.astype(np.int32)
    train = training.astype(np.int32)
    intersection = train @ q
    union = train.sum(axis=1) + q.sum() - intersection
    similarity = np.divide(intersection, union, out=np.zeros_like(intersection, dtype=np.float32), where=union > 0)
    return float(similarity.max(initial=0))


def _max_cosine(query: np.ndarray, training: np.ndarray) -> float:
    qnorm = float(np.linalg.norm(query))
    norms = np.linalg.norm(training, axis=1)
    if not qnorm:
        return 0.0
    sims = training @ query / np.maximum(norms * qnorm, 1e-12)
    return float(np.clip(sims.max(initial=0), -1.0, 1.0))


def _domain_thresholds(bundle, persist=True):
    if bundle.get("domain_thresholds") and "compound_tanimoto_median" in bundle["domain_thresholds"]:
        return bundle["domain_thresholds"]
    fps = np.unique(bundle["train_fingerprints"], axis=0)
    profiles = np.unique(bundle["train_protein_profiles"], axis=0)
    rng = np.random.default_rng(42)
    fp_sample = fps[rng.choice(len(fps), min(512, len(fps)), replace=False)].astype(np.int32)
    fp_train = fps.astype(np.int32)
    fp_inter = fp_sample @ fp_train.T
    fp_union = fp_sample.sum(axis=1)[:, None] + fp_train.sum(axis=1)[None, :] - fp_inter
    fp_sims = np.divide(fp_inter, fp_union, out=np.zeros_like(fp_inter, dtype=np.float32), where=fp_union > 0)
    # The sampled queries are members of the training set; remove self-similarity.
    for i, query in enumerate(fp_sample):
        same = np.flatnonzero(np.all(fp_train == query, axis=1))
        if len(same): fp_sims[i, same[0]] = -1
    fp_nearest = fp_sims.max(axis=1)
    p_train = profiles.astype(np.float32)
    p_norm = np.linalg.norm(p_train, axis=1)
    p_sims = p_train @ p_train.T / np.maximum(p_norm[:, None] * p_norm[None, :], 1e-12)
    np.fill_diagonal(p_sims, -1)
    protein_nearest = p_sims.max(axis=1) if len(p_sims) > 1 else np.array([0.0])
    thresholds = {
        "compound_tanimoto_min": float(np.quantile(fp_nearest, .05)),
        "compound_tanimoto_median": float(np.quantile(fp_nearest, .50)),
        "protein_composition_cosine_min": float(np.quantile(protein_nearest, .05)),
        "protein_composition_cosine_median": float(np.quantile(protein_nearest, .50)),
        "method": "5th-percentile domain floor and median support, estimated from sampled leave-one-out nearest-neighbor similarities among training entities",
    }
    bundle["domain_thresholds"] = thresholds
    if persist:
        model_path = _bundle_path(bundle["dataset"])
        joblib.dump(bundle, model_path, compress=3)
        if METRICS_PATH.is_file():
            report = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
            report["datasets"][bundle["dataset"]]["domain_thresholds"] = thresholds
            report["datasets"][bundle["dataset"]]["model_sha256"] = hashlib.sha256(model_path.read_bytes()).hexdigest()
            METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return thresholds


def _bundle_filename(dataset: str) -> str:
    served = (MODEL_DIR / "davis_served.joblib", MODEL_DIR / "compact" / "davis_served.npz")
    if dataset == "davis" and any(path.is_file() for path in served):
        return "davis_served.joblib"
    return f"{dataset}_random_forest.joblib"


def _bundle_path(dataset: str) -> Path:
    return MODEL_DIR / _bundle_filename(dataset)


def _compact_path(dataset: str) -> Path:
    return MODEL_DIR / "compact" / f"{_bundle_path(dataset).stem}.npz"


@lru_cache(maxsize=3)
def load_bundle(dataset: str):
    if dataset not in {"davis", "kiba", "bindingdb_kd"}:
        raise ValueError("Unknown baseline dataset.")
    path = _bundle_path(dataset)
    bundle = compact_forest.load_bundle(path, _compact_path(dataset))
    if bundle is not None:
        return bundle
    if not path.is_file():
        raise FileNotFoundError(f"No trained baseline is available for {dataset}.")
    return _load_joblib_bundle(dataset)


def _load_joblib_bundle(dataset: str, persist_thresholds=True):
    bundle = joblib.load(_bundle_path(dataset))
    if not bundle.get("domain_thresholds"):
        _domain_thresholds(bundle, persist=persist_thresholds)
    return bundle


def baseline_status():
    if not METRICS_PATH.is_file():
        return {"available": False, "datasets": {}}
    return {"available": True, **json.loads(METRICS_PATH.read_text(encoding="utf-8"))}


def predict(dataset: str, sequence: str, smiles_values: list[str]):
    bundle = load_bundle(dataset)
    model = bundle["model"]
    thresholds = bundle["domain_thresholds"]
    if bundle.get("protein_encoder") == "hashed_3mer_crc32_l2":
        protein = _protein_kmer_encoding(sequence)
    else:
        protein = _protein_encoding(sequence)
    if protein is None:
        raise ValueError("Target sequence contains no standard amino-acid residues.")
    protein_similarity = _max_cosine(protein, bundle["train_protein_profiles"])
    protein_far = protein_similarity < thresholds["protein_composition_cosine_min"]
    uncertainty_method = bundle.get("uncertainty_calibration", {}).get(
        "method", "validation-calibrated 90% split-conformal interval using random-forest tree spread"
    )

    rows: list[dict] = []
    scorable: list[tuple[int, np.ndarray]] = []
    for smiles in smiles_values:
        fp = _fingerprint(smiles)
        if fp is None:
            rows.append({"input": smiles, "valid": False, "error": "RDKit could not parse this SMILES.", "prediction": None, "uncertainty": {"status": "not computed"}})
            continue
        compound_similarity = _max_tanimoto(fp, bundle["train_fingerprints"])
        far = compound_similarity < thresholds["compound_tanimoto_min"] or protein_far
        domain = {"status": "outside" if far else "inside", "nearest_training_compound_tanimoto": compound_similarity, "nearest_training_target_composition_cosine": protein_similarity, "thresholds": thresholds}
        if far:
            rows.append({"input": smiles, "valid": True, "prediction": None, "affinity_scale": bundle["affinity_scale"], "confidence": "low", "confidence_basis": "nearest-neighbor support relative to the training-set distribution", "applicability_domain": domain, "uncertainty": {"status": "not estimated: query is outside the training applicability domain", "method": "nearest-neighbor domain check"}})
            continue
        confidence = "high" if compound_similarity >= thresholds["compound_tanimoto_median"] and protein_similarity >= thresholds["protein_composition_cosine_median"] else "medium"
        rows.append({"input": smiles, "valid": True, "prediction": None, "affinity_scale": bundle["affinity_scale"], "confidence": confidence, "confidence_basis": "nearest-neighbor support relative to the training-set distribution", "applicability_domain": domain, "uncertainty": None})
        scorable.append((len(rows) - 1, np.concatenate((fp.astype(np.float32), protein))))

    if scorable:
        # One pass per tree over every in-domain query, instead of one call per
        # (tree, query) pair: same values, far fewer scikit-learn round trips.
        X = np.stack([features for _, features in scorable])
        if isinstance(model, compact_forest.CompactForest):
            tree_values = model.tree_values(X)
        else:
            tree_values = np.stack([tree.predict(X) for tree in model.estimators_]).astype(np.float64)
        means = tree_values.mean(axis=0)
        spreads = tree_values.std(axis=0, ddof=1) if len(tree_values) > 1 else np.zeros(len(scorable))
        for position, (row_index, _) in enumerate(scorable):
            mean = float(means[position])
            radius = max(float(spreads[position]) * float(bundle["conformal_q90"]), 1e-6)
            rows[row_index]["prediction"] = mean
            rows[row_index]["uncertainty"] = {"method": uncertainty_method, "nominal_coverage": 0.90, "lower": mean - radius, "upper": mean + radius, "half_width": radius}

    return {"dataset": bundle["dataset"], "affinity_scale": bundle["affinity_scale"], "feature_spec": bundle["feature_spec"], "results": rows}
