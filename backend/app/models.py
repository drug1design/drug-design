from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Compound(Base):
    __tablename__ = "compounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chembl_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(255), index=True)
    smiles: Mapped[str | None] = mapped_column(Text)
    molecular_weight: Mapped[float | None] = mapped_column(Float)
    alogp: Mapped[float | None] = mapped_column(Float)
    max_phase: Mapped[str | None] = mapped_column(String(16))
    ro5_violations: Mapped[int | None] = mapped_column(Integer)

    activities: Mapped[list["Activity"]] = relationship(back_populates="compound")


class Protein(Base):
    __tablename__ = "proteins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chembl_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    organism: Mapped[str | None] = mapped_column(String(128))
    target_type: Mapped[str | None] = mapped_column(String(64))
    uniprot_id: Mapped[str | None] = mapped_column(String(32))
    pdb_id: Mapped[str | None] = mapped_column(String(8), index=True)
    fasta: Mapped[str | None] = mapped_column(Text)

    activities: Mapped[list["Activity"]] = relationship(back_populates="protein")


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        UniqueConstraint(
            "compound_id",
            "protein_id",
            "assay_chembl_id",
            "standard_type",
            "standard_relation",
            "standard_value",
            name="uq_activity_row",
        ),
        Index("ix_activity_pchembl", "pchembl_value"),
        Index("ix_activity_protein_pchembl", "protein_id", "pchembl_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    compound_id: Mapped[int] = mapped_column(ForeignKey("compounds.id"), index=True)
    protein_id: Mapped[int] = mapped_column(ForeignKey("proteins.id"), index=True)
    assay_chembl_id: Mapped[str | None] = mapped_column(String(32), index=True)
    assay_description: Mapped[str | None] = mapped_column(Text)
    assay_type: Mapped[str | None] = mapped_column(String(8))
    assay_organism: Mapped[str | None] = mapped_column(String(128))
    variant_mutation: Mapped[str | None] = mapped_column(String(128))
    standard_type: Mapped[str | None] = mapped_column(String(32), index=True)
    standard_relation: Mapped[str | None] = mapped_column(String(8))
    standard_value: Mapped[float | None] = mapped_column(Float)
    standard_units: Mapped[str | None] = mapped_column(String(32))
    pchembl_value: Mapped[float | None] = mapped_column(Float)
    document_year: Mapped[int | None] = mapped_column(Integer)
    document_journal: Mapped[str | None] = mapped_column(String(128))

    compound: Mapped[Compound] = relationship(back_populates="activities")
    protein: Mapped[Protein] = relationship(back_populates="activities")
