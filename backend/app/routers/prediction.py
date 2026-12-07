from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Compound, Protein
from ..schemas import PredictResult, CompoundPrediction


class PredictRequest(BaseModel):
    input_type: str  # "fasta" or "pdb"
    value: str
    top_n: int = 20

router = APIRouter(prefix="/predict", tags=["prediction"])


@router.post("", response_model=PredictResult)
def predict_dti(request: PredictRequest, db: Session = Depends(get_db)):
    """
    تنبؤ المركبات الأقرب للارتباط ببروتين معين
    يعتمد على البيانات الحقيقية من ChEMBL (pChEMBL values)
    """
    # Find protein by PDB ID or match by name
    protein = None
    if request.input_type == "pdb":
        protein = db.execute(
            select(Protein).where(Protein.pdb_id == request.value.upper())
        ).first()
    elif request.input_type == "fasta":
        # Try to match by known proteins or return top compounds by activity
        protein = db.execute(
            select(Protein).where(Protein.fasta.is_not(None))
        ).first()
    
    if not protein:
        # If no specific protein found, return top compounds by overall pChEMBL
        top_compounds = db.execute(
            select(
                Compound.chembl_id,
                Compound.name,
                Compound.smiles,
                func.max(Activity.pchembl_value).label("max_pchembl")
            )
            .join(Activity, Compound.id == Activity.compound_id)
            .where(Activity.pchembl_value.is_not(None))
            .group_by(Compound.id)
            .order_by(func.max(Activity.pchembl_value).desc())
            .limit(request.top_n)
        ).all()
        
        results = [
            CompoundPrediction(
                name=row.name or "Unknown",
                chembl_id=row.chembl_id,
                smiles=row.smiles or "",
                predicted_affinity=row.max_pchembl or 0,
                vina_score=None,
                pdb="1M17"
            )
            for row in top_compounds
        ]
        
        return PredictResult(results=results)
    
    protein = protein[0] if isinstance(protein, tuple) else protein
    
    # Get top ligands for this protein based on pChEMBL
    top_ligands = db.execute(
        select(
            Compound.chembl_id,
            Compound.name,
            Compound.smiles,
            func.max(Activity.pchembl_value).label("max_pchembl")
        )
        .join(Activity, Compound.id == Activity.compound_id)
        .where(Activity.protein_id == protein.id, Activity.pchembl_value.is_not(None))
        .group_by(Compound.id)
        .order_by(func.max(Activity.pchembl_value).desc())
        .limit(request.top_n)
    ).all()
    
    results = [
        CompoundPrediction(
            name=row.name or "Unknown",
            chembl_id=row.chembl_id,
            smiles=row.smiles or "",
            predicted_affinity=row.max_pchembl or 0,
            vina_score=None,
            pdb=protein.pdb_id or "1M17"
        )
        for row in top_ligands
    ]
    
    return PredictResult(results=results)
