import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Activity, Compound, Protein

router = APIRouter(tags=["system"])
ROOT = Path(__file__).resolve().parents[2]
METRIC_FILES = {
    "dl": ROOT / "models" / "dti_metrics.json",
    "ml": ROOT / "models" / "dti_benchmark_metrics.json",
    "tox21": ROOT / "models" / "tox21_metrics.json",
}


class BatchRequest(BaseModel):
    compounds: list[str] = Field(min_length=1, max_length=100)
    protein: str | None = Field(default=None, max_length=32)
    top_n: int = Field(default=20, ge=1, le=100)


class AdmetRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=4096)


def _read_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _rdkit_available():
    try:
        from rdkit import Chem
        Chem.MolFromSmiles("CC")
        return True
    except Exception:
        return False


@router.get("/health")
def health():
    return {"status": "ok", "layer": "data", "version": "1.0.0"}


@router.get("/model/status")
def model_status():
    dl_metrics = _read_json(METRIC_FILES["dl"])
    ml_metrics = _read_json(METRIC_FILES["ml"])
    tox21_metrics = (
        _read_json(METRIC_FILES["tox21"])
        if settings.ENABLE_TOX21
        else None
    )
    dl_available = bool(dl_metrics and dl_metrics.get("metrics", {}).get("roc_auc", 0) >= 0.55)
    ml_ready = bool(ml_metrics and ml_metrics.get("deployment_ready"))
    return {
        "available": dl_available,
        "type": "Dual-GRU DTI classifier" if dl_available else "pChEMBL ranking fallback",
        "reason": None if dl_available else "Trained model is missing or did not exceed chance on cold-protein validation.",
        "metrics": dl_metrics,
        "metrics_caveat": "Metrics are not prospective or clinical validation.",
        "ml_baseline": {
            "available": bool(ml_metrics),
            "type": "Hashed character n-gram logistic regression" if ml_metrics else None,
            "metrics": ml_metrics,
            "deployment_ready": ml_ready,
            "reason": None if ml_ready else "Cold-protein benchmark is not deployment-ready.",
        },
        "chemistry_tools": {
            "rdkit_available": _rdkit_available(),
            "reason": None if _rdkit_available() else "RDKit could not load its native extension in this Python environment",
        },
        "docking": {"available": False, "reason": "No molecular docking executable is configured"},
        "admet": {
            "enabled": settings.ENABLE_TOX21,
            "available": bool(tox21_metrics),
            "type": "Tox21 assay classifier" if tox21_metrics else None,
            "metrics": tox21_metrics,
            "scope": "12 specific in-vitro assay endpoints; not a complete ADMET profile",
        },
        "reason": None,
        "scope": "Experimental evidence plus exploratory model status",
    }


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    proteins = db.scalar(select(func.count()).select_from(Protein)) or 0
    compounds = db.scalar(select(func.count()).select_from(Compound)) or 0
    activities = db.scalar(select(func.count()).select_from(Activity)) or 0
    pchembl = db.scalar(
        select(func.count()).select_from(Activity).where(Activity.pchembl_value.is_not(None))
    ) or 0
    return {
        "proteins": proteins,
        "compounds": compounds,
        "activities": activities,
        "activities_with_pchembl": pchembl,
    }


@router.get("/evidence")
def evidence(db: Session = Depends(get_db)):
    proteins = db.scalar(select(func.count()).select_from(Protein)) or 0
    compounds = db.scalar(select(func.count()).select_from(Compound)) or 0
    activities = db.scalar(select(func.count()).select_from(Activity)) or 0
    pchembl = db.scalar(
        select(func.count()).select_from(Activity).where(Activity.pchembl_value.is_not(None))
    ) or 0
    missing_smiles = db.scalar(
        select(func.count()).select_from(Compound).where(
            (Compound.smiles.is_(None)) | (Compound.smiles == "")
        )
    ) or 0
    missing_fasta = db.scalar(
        select(func.count()).select_from(Protein).where(
            (Protein.fasta.is_(None)) | (Protein.fasta == "")
        )
    ) or 0
    organism_count = db.scalar(
        select(func.count(func.distinct(Protein.organism))).where(Protein.organism.is_not(None))
    ) or 0
    year_row = db.execute(
        select(func.min(Activity.document_year), func.max(Activity.document_year))
        .where(Activity.document_year.is_not(None))
    ).one()
    assay_rows = db.execute(
        select(func.coalesce(Activity.standard_type, "Unknown").label("type"), func.count().label("count"))
        .group_by(func.coalesce(Activity.standard_type, "Unknown"))
        .order_by(func.count().desc())
        .limit(12)
    ).all()
    return {
        "dataset": {
            "proteins": proteins,
            "compounds": compounds,
            "activities": activities,
            "activities_with_pchembl": pchembl,
            "pchembl_coverage": round(pchembl / activities, 4) if activities else 0,
            "missing_smiles": missing_smiles,
            "missing_fasta": missing_fasta,
            "year_range": [year_row[0], year_row[1]] if year_row[0] is not None else None,
            "organism_coverage": organism_count,
            "assay_types": [{"type": row.type, "count": row.count} for row in assay_rows],
        },
        "model_card": model_status(),
        "limitations": [
            "Historical pChEMBL activity values describe recorded assay results.",
            "Unrecorded compound-target pairs are provisional negatives and are not confirmed inactive.",
        ],
    }


@router.post("/batch-predict")
def batch_predict(payload: BatchRequest, db: Session = Depends(get_db)):
    protein = None
    if payload.protein:
        protein = db.execute(
            select(Protein).where(
                (Protein.chembl_id == payload.protein.upper())
                | (Protein.pdb_id == payload.protein.upper())
            )
        ).scalars().first()

    resolved = []
    unresolved = []
    for raw in payload.compounds[: payload.top_n]:
        token = raw.strip()
        if not token:
            continue
        compound = db.execute(
            select(Compound).where(
                (Compound.chembl_id == token.upper())
                | (Compound.name == token)
                | (Compound.smiles == token)
            )
        ).scalars().first()
        if compound is None:
            unresolved.append(token)
            continue
        protein_affinity = None
        if protein:
            protein_affinity = db.scalar(
                select(func.max(Activity.pchembl_value)).where(
                    (Activity.compound_id == compound.id)
                    & (Activity.protein_id == protein.id)
                )
            )
        resolved.append({
            "name": compound.name or "Unknown",
            "chembl_id": compound.chembl_id,
            "smiles": compound.smiles or "",
            "predicted_affinity": protein_affinity if protein_affinity is not None else 0,
            "protein_affinity": protein_affinity,
            "vina_score": None,
            "pdb": protein.pdb_id if protein else None,
            "evidence_type": "ChEMBL activity lookup",
        })
    return {
        "results": resolved,
        "unresolved": unresolved,
        "count": len(resolved),
        "model": model_status(),
        "caveat": "Historical ChEMBL evidence lookup; see screening results for model outputs.",
    }


@router.post("/admet")
def admet(payload: AdmetRequest):
    if not settings.ENABLE_TOX21:
        raise HTTPException(
            status_code=404,
            detail={"error": "feature_disabled", "detail": "This feature is not enabled."},
        )
    # The implementation deliberately reports absence when no validated model exists.
    tox21_metrics = _read_json(METRIC_FILES["tox21"])
    model_path = ROOT / "models" / "tox21_model.pt"
    if tox21_metrics is None or not model_path.exists():
        raise HTTPException(
            status_code=503,
            detail={"error": "unavailable", "detail": "Tox21 model is unavailable."},
        )
    return {
        "available": False,
        "detail": "Tox21 model loading is not active in the FastAPI runtime.",
        "source": "DeepChem public Tox21 dataset",
        "source_url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz",
        "predictions": [],
        "metrics": tox21_metrics,
        "interpretation": "Uncalibrated exploratory assay scores only.",
    }
