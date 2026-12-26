"""Serve the Tox21 in-vitro assay classifiers.

The assay forests are fitted by ``scripts/train_tox21_model.py`` and stored in
one joblib bundle. Inference needs scikit-learn and RDKit only, which the API
already carries for the affinity models, so this endpoint no longer depends on
a deep-learning runtime.

Scores are per-assay probabilities of measured in-vitro activity. They are not
calibrated against any clinical toxicity outcome.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import Descriptors, MACCSkeys, rdFingerprintGenerator

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "models" / "tox21_model.joblib"
METRICS_PATH = ROOT / "models" / "tox21_metrics.json"

MODEL_NAME = "Per-assay RandomForestClassifier on RDKit fingerprints and descriptors"
SOURCE_URL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz"
INTERPRETATION = (
    "Probability of measured activity in each in-vitro assay. Not a complete ADMET "
    "profile and not a clinical toxicity determination."
)
MINIMUM_MACRO_ROC_AUC = 0.5


@lru_cache(maxsize=1)
def _bundle():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError("No trained Tox21 model is available.")
    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def _generators(morgan2_bits: int, morgan3_bits: int):
    return (
        rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=morgan2_bits),
        rdFingerprintGenerator.GetMorganGenerator(radius=3, fpSize=morgan3_bits),
    )


def metrics():
    if not METRICS_PATH.is_file():
        return None
    try:
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def available() -> bool:
    """True when a trained bundle exists and cleared the discrimination gate."""
    if not MODEL_PATH.is_file():
        return False
    report = metrics()
    if not report or (report.get("macro_roc_auc") or 0) <= MINIMUM_MACRO_ROC_AUC:
        return False
    # The bundle is deliberately not unpickled here. /api/model/status asks this
    # question on every page load, and on a serverless function reading the
    # forests costs about 300 MB of memory and a second and a half. ``predict``
    # loads them and answers 503 if that fails.
    return True


def _features(smiles: str, bundle):
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return None
    morgan2_bits = bundle["morgan2_bits"]
    morgan3_bits = bundle["morgan3_bits"]
    morgan2_generator, morgan3_generator = _generators(morgan2_bits, morgan3_bits)
    morgan2 = np.zeros((morgan2_bits,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(morgan2_generator.GetFingerprint(molecule), morgan2)
    morgan3 = np.zeros((morgan3_bits,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(morgan3_generator.GetFingerprint(molecule), morgan3)
    maccs = np.zeros((167,), dtype=np.uint8)
    DataStructs.ConvertToNumpyArray(MACCSkeys.GenMACCSKeys(molecule), maccs)
    functions = dict(Descriptors._descList)
    descriptors = np.empty(len(bundle["descriptor_names"]), dtype=np.float32)
    for index, name in enumerate(bundle["descriptor_names"]):
        function = functions.get(name)
        try:
            value = float(function(molecule)) if function else 0.0
        except Exception:  # noqa: BLE001 - RDKit descriptors raise assorted errors
            value = 0.0
        descriptors[index] = value if np.isfinite(value) else 0.0
    return np.concatenate(
        (
            morgan2.astype(np.float32),
            morgan3.astype(np.float32),
            maccs.astype(np.float32),
            descriptors,
        )
    ).reshape(1, -1)


def predict(smiles: str):
    """Score one molecule against every trained assay."""
    smiles = (smiles or "").strip()
    if not smiles:
        raise ValueError("A non-empty SMILES string is required.")
    if len(smiles) > 4096:
        raise ValueError("SMILES input must be 4096 characters or fewer.")
    bundle = _bundle()
    features = _features(smiles, bundle)
    if features is None:
        raise ValueError("RDKit could not parse this SMILES.")
    report = metrics() or {}
    assay_metrics = report.get("tasks", {})
    predictions = []
    for task in bundle["tasks"]:
        model = bundle["models"].get(task)
        if model is None:
            continue
        score = float(model.predict_proba(features)[0, 1])
        task_report = assay_metrics.get(task, {})
        predictions.append(
            {
                "assay": task,
                "assay_activity_score": score,
                "holdout_roc_auc": task_report.get("roc_auc"),
            }
        )
    return {
        "available": True,
        "model": MODEL_NAME,
        "source": "DeepChem public Tox21 dataset",
        "source_url": SOURCE_URL,
        "interpretation": INTERPRETATION,
        "predictions": predictions,
        "metrics": report or None,
    }
