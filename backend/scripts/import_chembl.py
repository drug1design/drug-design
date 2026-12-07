"""استيراد ملف ChEMBL CSV أو Excel إلى SQLite. طبقة البيانات فقط."""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import DB_PATH, init_db  # noqa: E402

EGFR_FASTA = """>EGFR_HUMAN kinase domain
GEAPNQALLRILKETEFKKIKVLGSGAFGTVYKGLWIPEGEKVKIPVAIKELREATSPKANKEILDEAYVMASVDNPHVCRLLGICLTSTVQLITQLMPFGCLLDYVREHKDNIGSQYLLNWCVQIAKGMNYLEDRRLVHRDLAARNVLVKTPQHVKITDFGLAKLLGAEEKEYHAEGGKVPIKWMALESILHRIYTHQSDVWSYGVTVWELMTFGSKPYDGIPASEISSILEKGERLPQPPICTIDVYMIMVKCWMIDADSRPKFRELIIEFSKMARDPQRYLVIQGDERMHLPSPTDSNFYRALMDEEDMDDVVDADEYLIPQQG
"""

KNOWN_PROTEINS = {
    "CHEMBL203": {
        "uniprot_id": "P00533",
        "pdb_id": "1M17",
        "fasta": EGFR_FASTA.strip(),
    }
}

DEFAULT_CSV = Path(r"d:\IT project\DOWNLOAD-HcdFa9vKRbPfgMneS6Cs-09fw1VBDenH4BxA9J1MAIM_eq_.csv")
DEFAULT_EXCEL = Path(r"d:\IT project\KiBA.xlsx")


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip().strip("'").strip()
    if text in {"", "None", "null"}:
        return None
    return text


def to_float(value: str | None) -> float | None:
    text = clean(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value: str | None) -> int | None:
    number = to_float(value)
    if number is None:
        return None
    return int(number)


def process_row(row: dict, compounds: dict, proteins: dict, activities: list, seen_activity: set) -> None:
    mol_id = clean(row.get("Molecule ChEMBL ID"))
    target_id = clean(row.get("Target ChEMBL ID"))
    if not mol_id or not target_id:
        return

    if mol_id not in compounds:
        compounds[mol_id] = (
            mol_id,
            clean(row.get("Molecule Name")),
            clean(row.get("Smiles")),
            to_float(row.get("Molecular Weight")),
            to_float(row.get("AlogP")),
            clean(row.get("Molecule Max Phase")),
            to_int(row.get("#RO5 Violations")),
        )
    else:
        existing = compounds[mol_id]
        name = existing[1] or clean(row.get("Molecule Name"))
        smiles = existing[2] or clean(row.get("Smiles"))
        compounds[mol_id] = (mol_id, name, smiles, existing[3], existing[4], existing[5], existing[6])

    extra = KNOWN_PROTEINS.get(target_id, {})
    if target_id not in proteins:
        proteins[target_id] = (
            target_id,
            clean(row.get("Target Name")) or target_id,
            clean(row.get("Target Organism")),
            clean(row.get("Target Type")),
            extra.get("uniprot_id"),
            extra.get("pdb_id"),
            extra.get("fasta"),
        )

    key = (
        mol_id,
        target_id,
        clean(row.get("Assay ChEMBL ID")),
        clean(row.get("Standard Type")),
        clean(row.get("Standard Relation")),
        to_float(row.get("Standard Value")),
    )
    if key in seen_activity:
        return
    seen_activity.add(key)
    activities.append(
        (
            mol_id,
            target_id,
            clean(row.get("Assay ChEMBL ID")),
            clean(row.get("Assay Description")),
            clean(row.get("Assay Type")),
            clean(row.get("Assay Organism")),
            clean(row.get("Assay Variant Mutation")),
            clean(row.get("Standard Type")),
            clean(row.get("Standard Relation")),
            to_float(row.get("Standard Value")),
            clean(row.get("Standard Units")),
            to_float(row.get("pChEMBL Value")),
            to_int(row.get("Document Year")),
            clean(row.get("Document Journal")),
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--excel", type=Path, default=DEFAULT_EXCEL)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    # Determine which file to use
    data_file = None
    file_type = None
    if args.csv and args.csv.exists():
        data_file = args.csv
        file_type = "csv"
    elif args.excel and args.excel.exists():
        data_file = args.excel
        file_type = "excel"
    else:
        raise SystemExit(f"Neither CSV nor Excel file found. Checked: {args.csv}, {args.excel}")

    if args.reset and DB_PATH.exists():
        DB_PATH.unlink()

    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=OFF")
    cur = conn.cursor()

    compounds: dict[str, tuple] = {}
    proteins: dict[str, tuple] = {}
    activities: list[tuple] = []
    seen_activity: set[tuple] = set()

    if file_type == "csv":
        with data_file.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=";")
            for i, row in enumerate(reader, start=1):
                process_row(row, compounds, proteins, activities, seen_activity)
                if i % 10000 == 0:
                    print(f"parsed {i:,} rows...", flush=True)
    elif file_type == "excel":
        try:
            import pandas as pd
        except ImportError:
            raise SystemExit("pandas and openpyxl required for Excel import. Install with: pip install pandas openpyxl")
        
        df = pd.read_excel(data_file)
        for i, row in df.iterrows():
            process_row(row.to_dict(), compounds, proteins, activities, seen_activity)
            if (i + 1) % 10000 == 0:
                print(f"parsed {i + 1:,} rows...", flush=True)

    print(f"compounds={len(compounds):,} proteins={len(proteins):,} activities={len(activities):,}")

    cur.executemany(
        """
        INSERT INTO compounds (chembl_id, name, smiles, molecular_weight, alogp, max_phase, ro5_violations)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(chembl_id) DO UPDATE SET
          name=COALESCE(excluded.name, compounds.name),
          smiles=COALESCE(excluded.smiles, compounds.smiles)
        """,
        list(compounds.values()),
    )
    cur.executemany(
        """
        INSERT INTO proteins (chembl_id, name, organism, target_type, uniprot_id, pdb_id, fasta)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(chembl_id) DO UPDATE SET
          name=excluded.name,
          organism=excluded.organism,
          target_type=excluded.target_type,
          uniprot_id=COALESCE(excluded.uniprot_id, proteins.uniprot_id),
          pdb_id=COALESCE(excluded.pdb_id, proteins.pdb_id),
          fasta=COALESCE(excluded.fasta, proteins.fasta)
        """,
        list(proteins.values()),
    )
    conn.commit()

    compound_ids = {cid: pk for cid, pk in cur.execute("SELECT chembl_id, id FROM compounds")}
    protein_ids = {cid: pk for cid, pk in cur.execute("SELECT chembl_id, id FROM proteins")}

    mapped = [
        (compound_ids[mol_id], protein_ids[target_id], *rest)
        for mol_id, target_id, *rest in activities
    ]

    cur.executemany(
        """
        INSERT OR IGNORE INTO activities (
          compound_id, protein_id, assay_chembl_id, assay_description, assay_type,
          assay_organism, variant_mutation, standard_type, standard_relation,
          standard_value, standard_units, pchembl_value, document_year, document_journal
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        mapped,
    )
    conn.commit()
    conn.execute("ANALYZE")
    conn.close()
    print(f"done -> {DB_PATH}")


if __name__ == "__main__":
    main()
