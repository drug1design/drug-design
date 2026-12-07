from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Compound, Protein
from ..schemas import ProteinOut, ProteinPage, TopLigandOut

router = APIRouter(prefix="/proteins", tags=["proteins"])


def _count_subq():
    return (
        select(Activity.protein_id, func.count().label("activity_count"))
        .group_by(Activity.protein_id)
        .subquery()
    )


@router.get("", response_model=ProteinPage)
def list_proteins(
    q: str | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    counts = _count_subq()
    stmt = select(Protein, func.coalesce(counts.c.activity_count, 0)).outerjoin(
        counts, counts.c.protein_id == Protein.id
    )
    count_stmt = select(func.count()).select_from(Protein)
    if q:
        like = f"%{q.strip()}%"
        filt = or_(
            Protein.chembl_id.ilike(like),
            Protein.name.ilike(like),
            Protein.pdb_id.ilike(like),
            Protein.uniprot_id.ilike(like),
        )
        stmt = stmt.where(filt)
        count_stmt = count_stmt.where(filt)
    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(func.coalesce(counts.c.activity_count, 0).desc(), Protein.name)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        ProteinOut(
            chembl_id=p.chembl_id,
            name=p.name,
            organism=p.organism,
            target_type=p.target_type,
            uniprot_id=p.uniprot_id,
            pdb_id=p.pdb_id,
            fasta=None,
            activity_count=n,
        )
        for p, n in rows
    ]
    return ProteinPage(total=total, limit=limit, offset=offset, items=items)


@router.get("/{chembl_id}", response_model=ProteinOut)
def get_protein(chembl_id: str, db: Session = Depends(get_db)):
    counts = _count_subq()
    row = db.execute(
        select(Protein, func.coalesce(counts.c.activity_count, 0))
        .outerjoin(counts, counts.c.protein_id == Protein.id)
        .where(Protein.chembl_id == chembl_id.upper())
    ).first()
    if not row:
        raise HTTPException(404, "البروتين غير موجود")
    p, n = row
    return ProteinOut(
        chembl_id=p.chembl_id,
        name=p.name,
        organism=p.organism,
        target_type=p.target_type,
        uniprot_id=p.uniprot_id,
        pdb_id=p.pdb_id,
        fasta=p.fasta,
        activity_count=n,
    )


@router.get("/{chembl_id}/top-ligands", response_model=list[TopLigandOut])
def top_ligands(
    chembl_id: str,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    protein = db.scalar(select(Protein).where(Protein.chembl_id == chembl_id.upper()))
    if not protein:
        raise HTTPException(404, "البروتين غير موجود")

    ranked = (
        select(
            Compound.chembl_id,
            Compound.name,
            Compound.smiles,
            Activity.pchembl_value,
            Activity.standard_type,
            Activity.standard_value,
            Activity.standard_units,
            Activity.assay_chembl_id,
            func.row_number()
            .over(partition_by=Compound.id, order_by=Activity.pchembl_value.desc())
            .label("rn"),
        )
        .join(Compound, Compound.id == Activity.compound_id)
        .where(Activity.protein_id == protein.id, Activity.pchembl_value.is_not(None))
        .subquery()
    )
    rows = db.execute(
        select(ranked).where(ranked.c.rn == 1).order_by(ranked.c.pchembl_value.desc()).limit(limit)
    ).all()
    return [
        TopLigandOut(
            chembl_id=r.chembl_id,
            name=r.name,
            smiles=r.smiles,
            pchembl_value=r.pchembl_value,
            standard_type=r.standard_type,
            standard_value=r.standard_value,
            standard_units=r.standard_units,
            assay_chembl_id=r.assay_chembl_id,
            pdb=protein.pdb_id,
        )
        for r in rows
    ]
