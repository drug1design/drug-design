from fastapi import APIRouter, Depends
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Compound, Protein
from ..schemas import StatsOut

router = APIRouter(tags=["stats"])


@router.get("/stats", response_model=StatsOut)
def get_stats(db: Session = Depends(get_db)):
    proteins = db.scalar(select(func.count()).select_from(Protein)) or 0
    compounds = db.scalar(select(func.count()).select_from(Compound)) or 0
    activities = db.scalar(select(func.count()).select_from(Activity)) or 0
    with_p = (
        db.scalar(
            select(func.count()).select_from(Activity).where(Activity.pchembl_value.is_not(None))
        )
        or 0
    )
    assay_types = [
        row[0]
        for row in db.execute(
            select(distinct(Activity.assay_type))
            .where(Activity.assay_type.is_not(None))
            .order_by(Activity.assay_type)
        )
    ]
    standard_types = [
        row[0]
        for row in db.execute(
            select(distinct(Activity.standard_type))
            .where(Activity.standard_type.is_not(None))
            .order_by(Activity.standard_type)
        )
    ]
    return StatsOut(
        proteins=proteins,
        compounds=compounds,
        activities=activities,
        activities_with_pchembl=with_p,
        assay_types=assay_types,
        standard_types=standard_types,
    )
