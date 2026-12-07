from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Compound, Protein
from ..schemas import ActivityOut, ActivityPage

router = APIRouter(prefix="/activities", tags=["activities"])


@router.get("", response_model=ActivityPage)
def list_activities(
    q: str | None = Query(None),
    protein: str | None = Query(None, description="Target ChEMBL ID"),
    compound: str | None = Query(None, description="Molecule ChEMBL ID"),
    standard_type: str | None = None,
    min_pchembl: float | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Activity, Compound, Protein)
        .join(Compound, Compound.id == Activity.compound_id)
        .join(Protein, Protein.id == Activity.protein_id)
    )
    count_stmt = (
        select(func.count())
        .select_from(Activity)
        .join(Compound, Compound.id == Activity.compound_id)
        .join(Protein, Protein.id == Activity.protein_id)
    )

    def apply(s):
        if protein:
            s = s.where(Protein.chembl_id == protein.upper())
        if compound:
            s = s.where(Compound.chembl_id == compound.upper())
        if standard_type:
            s = s.where(Activity.standard_type == standard_type)
        if min_pchembl is not None:
            s = s.where(Activity.pchembl_value >= min_pchembl)
        if q:
            like = f"%{q.strip()}%"
            s = s.where(
                (Compound.name.ilike(like))
                | (Compound.chembl_id.ilike(like))
                | (Protein.name.ilike(like))
                | (Activity.assay_chembl_id.ilike(like))
            )
        return s

    stmt = apply(stmt)
    count_stmt = apply(count_stmt)
    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(Activity.pchembl_value.desc().nulls_last(), Activity.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        ActivityOut(
            id=a.id,
            compound_chembl_id=c.chembl_id,
            compound_name=c.name,
            smiles=c.smiles,
            protein_chembl_id=p.chembl_id,
            protein_name=p.name,
            pdb_id=p.pdb_id,
            assay_chembl_id=a.assay_chembl_id,
            assay_description=a.assay_description,
            assay_type=a.assay_type,
            variant_mutation=a.variant_mutation,
            standard_type=a.standard_type,
            standard_relation=a.standard_relation,
            standard_value=a.standard_value,
            standard_units=a.standard_units,
            pchembl_value=a.pchembl_value,
            document_year=a.document_year,
            document_journal=a.document_journal,
        )
        for a, c, p in rows
    ]
    return ActivityPage(total=total, limit=limit, offset=offset, items=items)
