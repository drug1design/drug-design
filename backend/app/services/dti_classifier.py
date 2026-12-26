"""Serve the DTI activity classifier.

The gradient-boosted model is fitted by ``scripts/train_dti_classifier.py`` on
compound-target pairs whose labels are both experimentally measured, drawn from
ChEMBL, DAVIS, BindingDB_Kd and KIBA on one -log10 molar affinity scale: active at >= 6, inactive at
<= 5. It answers "is this pair likely to have been measured
as active", which is a different question from the affinity regressor's
"how strong is the binding" and is served alongside it, not instead of it.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
from rdkit import Chem, DataStructs, RDLogger
from rdkit.Chem import rdFingerprintGenerator

from app.services.dti_baseline import _protein_kmer_encoding

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "models" / "dti_classifier.joblib"
METRICS_PATH = ROOT / "models" / "dti_classifier_metrics.json"

# The random split is the one the serving artifact is fitted for, so its metric
# is the gate. Anything at or below chance must not be served.
GATE_SPLIT = "random"
MINIMUM_ROC_AUC = 0.5


@lru_cache(maxsize=1)
def _bundle():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError("No trained DTI classifier is available.")
    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def _generator(bits: int, radius: int):
    return rdFingerprintGenerator.GetMorganGenerator(radius=radius, fpSize=bits)


def metrics():
    if not METRICS_PATH.is_file():
        return None
    try:
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def gate_roc_auc():
    report = metrics() or {}
    return (report.get("splits", {}).get(GATE_SPLIT) or {}).get("roc_auc")


def available() -> bool:
    """True when a trained artifact exists and beat chance on its own holdout."""
    if not MODEL_PATH.is_file():
        return False
    roc_auc = gate_roc_auc()
    if roc_auc is None or float(roc_auc) <= MINIMUM_ROC_AUC:
        return False
    # Availability is answered from the metrics gate alone: see the same note in
    # app/services/admet.py. ``classify`` unpickles the model and answers 503 if
    # the artifact cannot be read.
    return True


def _protein_sequence(value: str) -> str:
    return "".join(
        line.strip().upper()
        for line in str(value or "").splitlines()
        if line.strip() and not line.startswith(">")
    )


def classify(target_sequence: str, smiles_values: list[str]):
    """Score each compound against one target sequence."""
    bundle = _bundle()
    model = bundle["model"]
    protein = _protein_kmer_encoding(
        _protein_sequence(target_sequence), bundle["protein_features"]
    )
    if protein is None:
        raise ValueError("Target sequence contains no standard amino-acid residues.")
    generator = _generator(bundle["fp_bits"], bundle["fp_radius"])

    rows: list[dict] = []
    scorable: list[tuple[int, np.ndarray]] = []
    for smiles in smiles_values:
        molecule = Chem.MolFromSmiles(smiles)
        if molecule is None:
            rows.append(
                {
                    "input": smiles,
                    "valid": False,
                    "error": "RDKit could not parse this SMILES.",
                    "active_probability": None,
                }
            )
            continue
        bits = np.zeros((bundle["fp_bits"],), dtype=np.uint8)
        DataStructs.ConvertToNumpyArray(generator.GetFingerprint(molecule), bits)
        rows.append({"input": smiles, "valid": True, "active_probability": None})
        scorable.append((len(rows) - 1, np.concatenate((bits.astype(np.float32), protein))))

    if scorable:
        features = np.stack([vector for _, vector in scorable])
        probabilities = model.predict_proba(features)[:, 1]
        for position, (row_index, _) in enumerate(scorable):
            probability = float(probabilities[position])
            rows[row_index]["active_probability"] = probability
            rows[row_index]["predicted_label"] = "active" if probability >= 0.5 else "inactive"

    report = metrics() or {}
    return {
        "task": report.get("task"),
        "model": report.get("model"),
        "active_threshold": bundle["active_threshold"],
        "inactive_threshold": bundle["inactive_threshold"],
        "holdout_roc_auc": gate_roc_auc(),
        "interpretation": (
            "Probability that this pair would be measured as active at an affinity of "
            f"{bundle['active_threshold']} or stronger on the -log10 molar scale. "
            "Retrospective over published measurements from ChEMBL, DAVIS, BindingDB and KIBA; "
            "per-split holdout results are in the metrics manifest."
        ),
        "results": rows,
    }


def status():
    report = metrics()
    if not report:
        return {"available": False, "reason": "No DTI classifier metrics manifest is present."}
    is_available = available()
    return {
        "available": is_available,
        "type": report.get("model") if is_available else None,
        "reason": None
        if is_available
        else "Trained classifier is missing or did not beat chance on its own holdout.",
        "task": report.get("task"),
        "metrics": report,
    }
