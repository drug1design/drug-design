from pydantic import BaseModel


class CompoundOut(BaseModel):
    chembl_id: str
    name: str | None
    smiles: str | None
    molecular_weight: float | None
    alogp: float | None
    max_phase: str | None
    ro5_violations: int | None
    activity_count: int = 0
    lipinski: dict | None = None
    tpsa: float | None = None
    hbd: int | None = None
    hba: int | None = None
    rotatable_bonds: int | None = None
    logp: float | None = None
    chemistry_status: dict | None = None

    class Config:
        from_attributes = True


class ProteinOut(BaseModel):
    chembl_id: str
    name: str
    organism: str | None
    target_type: str | None
    uniprot_id: str | None
    pdb_id: str | None
    fasta: str | None = None
    activity_count: int = 0

    class Config:
        from_attributes = True


class ActivityOut(BaseModel):
    id: int
    compound_chembl_id: str
    compound_name: str | None
    smiles: str | None
    protein_chembl_id: str
    protein_name: str
    pdb_id: str | None
    assay_chembl_id: str | None
    assay_description: str | None
    assay_type: str | None
    variant_mutation: str | None
    standard_type: str | None
    standard_relation: str | None
    standard_value: float | None
    standard_units: str | None
    pchembl_value: float | None
    document_year: int | None
    document_journal: str | None


class Page(BaseModel):
    total: int
    limit: int
    offset: int


class CompoundPage(Page):
    items: list[CompoundOut]


class ProteinPage(Page):
    items: list[ProteinOut]


class ActivityPage(Page):
    items: list[ActivityOut]


class StatsOut(BaseModel):
    proteins: int
    compounds: int
    activities: int
    activities_with_pchembl: int
    assay_types: list[str]
    standard_types: list[str]


class TopLigandOut(BaseModel):
    chembl_id: str
    name: str | None
    smiles: str | None
    pchembl_value: float
    standard_type: str | None
    standard_value: float | None
    standard_units: str | None
    assay_chembl_id: str | None
    pdb: str | None


class PredictRequest(BaseModel):
    input_type: str  # "fasta" or "pdb"
    value: str
    top_n: int = 20


class CompoundPrediction(BaseModel):
    name: str
    chembl_id: str
    smiles: str
    predicted_affinity: float
    vina_score: float | None
    pdb: str | None


class PredictResult(BaseModel):
    results: list[CompoundPrediction]
