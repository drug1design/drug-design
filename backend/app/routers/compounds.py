from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Compound
from ..schemas import CompoundOut, CompoundPage
from ..services.chemistry import molecular_descriptors

router = APIRouter(prefix="/compounds", tags=["compounds"])


def _count_subq():
    return (
        select(Activity.compound_id, func.count().label("activity_count"))
        .group_by(Activity.compound_id)
        .subquery()
    )


@router.get("", response_model=CompoundPage)
def list_compounds(
    q: str | None = Query(None, description="بحث بالاسم أو ChEMBL ID أو SMILES"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    counts = _count_subq()
    stmt = select(Compound, func.coalesce(counts.c.activity_count, 0)).outerjoin(
        counts, counts.c.compound_id == Compound.id
    )
    count_stmt = select(func.count()).select_from(Compound)
    if q:
        like = f"%{q.strip()}%"
        filt = or_(
            Compound.chembl_id.ilike(like),
            Compound.name.ilike(like),
            Compound.smiles.ilike(like),
        )
        stmt = stmt.where(filt)
        count_stmt = count_stmt.where(filt)
    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(func.coalesce(counts.c.activity_count, 0).desc(), Compound.chembl_id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        CompoundOut(
            chembl_id=c.chembl_id,
            name=c.name,
            smiles=c.smiles,
            molecular_weight=c.molecular_weight,
            alogp=c.alogp,
            max_phase=c.max_phase,
            ro5_violations=c.ro5_violations,
            activity_count=n,
        )
        for c, n in rows
    ]
    return CompoundPage(total=total, limit=limit, offset=offset, items=items)


@router.get("/{chembl_id}", response_model=CompoundOut)
def get_compound(chembl_id: str, db: Session = Depends(get_db)):
    counts = _count_subq()
    row = db.execute(
        select(Compound, func.coalesce(counts.c.activity_count, 0))
        .outerjoin(counts, counts.c.compound_id == Compound.id)
        .where(Compound.chembl_id == chembl_id.upper())
    ).first()
    if not row:
        raise HTTPException(404, "المركب غير موجود")
    c, n = row
    descriptors = molecular_descriptors(c.smiles)
    if not descriptors["chemistry_status"]["available"] and c.ro5_violations is not None:
        descriptors["lipinski"] = {
            "passes": c.ro5_violations == 0,
            "violations": c.ro5_violations,
            "molecular_weight": c.molecular_weight,
            "logp": c.alogp,
            "hbd": None,
            "hba": None,
            "rotatable_bonds": None,
            "source": "ChEMBL stored properties",
        }
    return CompoundOut(
        chembl_id=c.chembl_id,
        name=c.name,
        smiles=c.smiles,
        molecular_weight=c.molecular_weight,
        alogp=c.alogp,
        max_phase=c.max_phase,
        ro5_violations=c.ro5_violations,
        activity_count=n,
        **descriptors,
    )
