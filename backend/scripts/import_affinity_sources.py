"""Load the measured affinity sources into the application database.

The repository ships three measured affinity tables beside the ChEMBL
snapshot -- DAVIS, BindingDB_Kd and KIBA -- and until now they were read only
by the training scripts, so the site's target, compound and bioactivity pages
never showed them. This script loads them into ``data/dti.db`` next to the
ChEMBL rows, keeping every row's origin in a ``source`` column so the interface
can say where a record came from and no ChEMBL row is ever overwritten.

Identity, in both directions:

* A target is keyed by its amino-acid sequence, so the same protein reached
  through two sources collapses into one row rather than appearing twice. DAVIS
  names its targets by gene with the mutant or phospho-form in parentheses,
  and those sequences genuinely differ, so each stays a row of its own with the
  variant recorded.
* A compound is keyed by its RDKit canonical SMILES, and additionally by its
  ChEMBL id where the source carries one (KIBA does). A molecule already in the
  ChEMBL snapshot is reused, and its ChEMBL identity, name and properties are
  left untouched.

Values are stored on each source's own scale, never converted into something
they are not:

* DAVIS and BindingDB report Kd in nM, which is stored as ``Kd``/``nM`` with
  ``pchembl_value`` set to 9 - log10(Kd) -- the same -log10 molar scale the
  ChEMBL rows' pChEMBL already uses.
* KIBA's score fuses Ki, Kd and IC50 into a rescaled quantity with no fixed
  conversion, so it is stored as ``KIBA score`` with no units and no
  ``pchembl_value``. Anything that ranks by pChEMBL simply does not see it,
  which is the honest outcome.

Protein names come from UniProt: BindingDB and KIBA name targets by accession,
DAVIS by gene symbol. Resolved names are cached in
``data/uniprot_target_names.json`` so a rerun needs no network at all.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import math
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors, Lipinski

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "dti.db"
TDC_DIR = ROOT / "data" / "tdc"
NAME_CACHE = ROOT / "data" / "uniprot_target_names.json"

MIN_SEQUENCE_LENGTH = 20
# A dissociation constant below 1 pM is past what a binding assay can resolve,
# and BindingDB carries a handful of rows at 1e-6 nM that are a unit or
# transcription slip at the source rather than a measurement. They are dropped
# and counted: left in, those twelve rows sort above every real measurement on a
# page ranked by affinity.
MIN_MEASURABLE_KD_NM = 0.001
AA = set("ACDEFGHIKLMNPQRSTVWY")

TDC_RELEASE = "TDC Dataverse doi:10.7910/DVN/21LKWG"

SOURCES = {
    "davis": {
        "file": "davis.tab",
        "id_kind": "gene",
        "compound_prefix": "PUBCHEM",
        "standard_type": "Kd",
        "units": "nM",
        "assay_description": (
            "DAVIS kinase panel: dissociation constant measured against the full "
            f"compound set ({TDC_RELEASE})"
        ),
    },
    "bindingdb_kd": {
        "file": "bindingdb_kd.tab",
        "id_kind": "accession",
        "compound_prefix": "BDB",
        "standard_type": "Kd",
        "units": "nM",
        "assay_description": (
            "BindingDB: curated dissociation constant for this compound-target pair "
            f"({TDC_RELEASE})"
        ),
    },
    "kiba": {
        "file": "kiba.tab",
        "id_kind": "accession",
        "compound_prefix": "KIBA",
        "standard_type": "KIBA score",
        "units": None,
        "assay_description": (
            "KIBA: fused Ki, Kd and IC50 score on its own rescaled axis, not a "
            f"-log10 molar affinity ({TDC_RELEASE})"
        ),
    },
}

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_BATCH = 20
USER_AGENT = "drug-design-dataset-builder/1.0"
RETRIES = 4
BACKOFF_SECONDS = 5


def clean_sequence(value) -> str | None:
    joined = "".join(
        line.strip().upper()
        for line in str(value or "").splitlines()
        if line.strip() and not line.startswith(">")
    )
    if len("".join(char for char in joined if char in AA)) < MIN_SEQUENCE_LENGTH:
        return None
    return joined


def canonical_smiles(value) -> str | None:
    molecule = Chem.MolFromSmiles(str(value or "").strip())
    if molecule is None:
        return None
    return Chem.MolToSmiles(molecule)


def kd_to_pchembl(nanomolar: float) -> float | None:
    if nanomolar is None or not math.isfinite(nanomolar) or nanomolar <= 0:
        return None
    return 9.0 - math.log10(nanomolar)


def computed_properties(smiles: str) -> dict:
    """RDKit descriptors for a compound the ChEMBL snapshot does not carry.

    These are calculated, not measured, and the ``source`` column says the row
    did not come from ChEMBL, so nothing here is presented as a ChEMBL property.
    """
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return {}
    weight = Descriptors.MolWt(molecule)
    logp = Crippen.MolLogP(molecule)
    donors = Lipinski.NumHDonors(molecule)
    acceptors = Lipinski.NumHAcceptors(molecule)
    violations = sum(
        (weight > 500, logp > 5, donors > 5, acceptors > 10)
    )
    return {
        "molecular_weight": round(weight, 2),
        "alogp": round(logp, 2),
        "ro5_violations": violations,
        "inchikey": Chem.MolToInchiKey(molecule),
    }


# --------------------------------------------------------------------------
# UniProt names


def fetch_uniprot(query: str, fields: str, size: int):
    url = f"{UNIPROT_SEARCH}?" + urllib.parse.urlencode(
        {"query": query, "fields": fields, "format": "json", "size": size}
    )
    last_error = None
    for attempt in range(RETRIES):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            http.client.HTTPException,
            TimeoutError,
            ConnectionError,
            OSError,
            json.JSONDecodeError,
        ) as error:
            last_error = error
            if attempt == RETRIES - 1:
                break
            time.sleep(BACKOFF_SECONDS * (attempt + 1))
    print(f"  UniProt lookup failed, leaving these unresolved: {last_error}", flush=True)
    return None


def _entry_name(entry: dict) -> str | None:
    description = entry.get("proteinDescription") or {}
    for key in ("recommendedName", "submissionNames"):
        value = description.get(key)
        if isinstance(value, list):
            value = value[0] if value else None
        if value and value.get("fullName", {}).get("value"):
            return value["fullName"]["value"]
    return None


def resolve_names(accessions, genes, offline: bool) -> dict:
    """Return {key: {name, organism, accession}} for accessions and gene symbols."""
    cache = {}
    if NAME_CACHE.is_file():
        try:
            cache = json.loads(NAME_CACHE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cache = {}
    missing_accessions = sorted(a for a in accessions if a not in cache)
    missing_genes = sorted(g for g in genes if g not in cache)
    if offline:
        if missing_accessions or missing_genes:
            print(
                f"offline: {len(missing_accessions) + len(missing_genes)} targets keep their source identifier as a name",
                flush=True,
            )
        return cache

    for start in range(0, len(missing_accessions), UNIPROT_BATCH):
        batch = missing_accessions[start : start + UNIPROT_BATCH]
        query = " OR ".join(f"accession:{value}" for value in batch)
        payload = fetch_uniprot(query, "accession,protein_name,organism_name", len(batch) * 2)
        found = set()
        for entry in (payload or {}).get("results", []):
            accession = entry.get("primaryAccession")
            if accession in batch:
                cache[accession] = {
                    "name": _entry_name(entry),
                    "organism": (entry.get("organism") or {}).get("scientificName"),
                    "accession": accession,
                }
                found.add(accession)
        for accession in batch:
            cache.setdefault(accession, {"name": None, "organism": None, "accession": accession})
        print(f"  accessions {start + len(batch)}/{len(missing_accessions)} ({len(found)} resolved)", flush=True)

    for start in range(0, len(missing_genes), UNIPROT_BATCH):
        batch = missing_genes[start : start + UNIPROT_BATCH]
        query = (
            "(" + " OR ".join(f"gene:{value}" for value in batch) + ")"
            " AND organism_id:9606 AND reviewed:true"
        )
        payload = fetch_uniprot(query, "accession,gene_primary,protein_name,organism_name", len(batch) * 3)
        by_gene = {}
        for entry in (payload or {}).get("results", []):
            for gene in entry.get("genes", []) or []:
                symbol = (gene.get("geneName") or {}).get("value")
                if symbol and symbol.upper() in {value.upper() for value in batch}:
                    by_gene.setdefault(symbol.upper(), entry)
        for gene in batch:
            entry = by_gene.get(gene.upper())
            cache[gene] = {
                "name": _entry_name(entry) if entry else None,
                "organism": (entry.get("organism") or {}).get("scientificName") if entry else None,
                "accession": entry.get("primaryAccession") if entry else None,
            }
        print(f"  gene symbols {start + len(batch)}/{len(missing_genes)} ({len(by_gene)} resolved)", flush=True)

    NAME_CACHE.parent.mkdir(parents=True, exist_ok=True)
    NAME_CACHE.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")
    return cache


# --------------------------------------------------------------------------
# Database


def add_source_columns(connection: sqlite3.Connection) -> None:
    """Add the source column to each table and mark the existing rows ChEMBL."""
    for table in ("compounds", "proteins", "activities"):
        columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        if "source" not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN source TEXT")
            connection.execute(f"UPDATE {table} SET source = 'chembl' WHERE source IS NULL")
            print(f"  {table}: added source column", flush=True)
    connection.execute("CREATE INDEX IF NOT EXISTS ix_activities_source ON activities(source)")
    connection.execute("CREATE INDEX IF NOT EXISTS ix_compounds_source ON compounds(source)")
    connection.execute("CREATE INDEX IF NOT EXISTS ix_proteins_source ON proteins(source)")


DAVIS_TARGET = re.compile(r"^([A-Za-z0-9_.]+)(?:\((.+?)\))?(?:-(.+))?$")


def parse_davis_target(label: str):
    """Split a DAVIS target label into gene symbol and variant annotation.

    DAVIS writes targets as ``ABL1(T315I)`` or ``ABL1(F317I)-nonphosphorylated``,
    where the parenthesis is a point mutation and the suffix a phospho-form.
    Both change the sequence, so they stay separate targets, with the annotation
    recorded rather than dropped.
    """
    label = str(label).strip()
    match = DAVIS_TARGET.match(label)
    if not match:
        return label, None
    gene, mutation, suffix = match.group(1), match.group(2), match.group(3)
    annotation = ", ".join(part for part in (mutation, suffix) if part) or None
    return gene, annotation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Do not call UniProt; unresolved targets keep their source identifier as a name.",
    )
    parser.add_argument("--sources", nargs="*", default=sorted(SOURCES), choices=sorted(SOURCES))
    arguments = parser.parse_args()

    if not arguments.db.is_file():
        raise SystemExit(f"database not found: {arguments.db}")

    counters = Counter()
    frames = {}
    accessions, genes = set(), set()
    for name in arguments.sources:
        meta = SOURCES[name]
        path = TDC_DIR / meta["file"]
        if not path.is_file():
            print(f"skipping {name}: {path} is absent", flush=True)
            continue
        frame = pd.read_csv(path, sep="\t").drop_duplicates()
        frames[name] = frame
        counters[f"{name}_rows_read"] = len(frame)
        if meta["id_kind"] == "accession":
            accessions.update(str(value).strip() for value in frame["ID2"].unique())
        else:
            genes.update(parse_davis_target(value)[0] for value in frame["ID2"].unique())
    if not frames:
        raise SystemExit("no source files found")

    print(f"resolving {len(accessions)} accessions and {len(genes)} gene symbols through UniProt", flush=True)
    names = resolve_names(accessions, genes, arguments.offline)

    connection = sqlite3.connect(arguments.db)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    add_source_columns(connection)

    print("indexing the compounds already in the database", flush=True)
    compound_by_smiles = {}
    compound_by_chembl = {}
    for row in connection.execute("SELECT id, chembl_id, smiles FROM compounds"):
        compound_by_chembl[row["chembl_id"]] = row["id"]
        if row["smiles"]:
            canonical = canonical_smiles(row["smiles"])
            if canonical:
                compound_by_smiles.setdefault(canonical, row["id"])
    protein_by_sequence = {}
    for row in connection.execute("SELECT id, fasta FROM proteins WHERE fasta IS NOT NULL"):
        sequence = clean_sequence(row["fasta"])
        if sequence:
            protein_by_sequence.setdefault(sequence, row["id"])
    print(
        f"  {len(compound_by_smiles)} compounds by structure, {len(protein_by_sequence)} targets by sequence",
        flush=True,
    )

    taken_protein_ids = {
        row["chembl_id"] for row in connection.execute("SELECT chembl_id FROM proteins")
    }

    def unique_protein_identifier(identifier: str) -> str:
        if identifier not in taken_protein_ids:
            taken_protein_ids.add(identifier)
            return identifier
        for suffix in range(2, 100):
            candidate = f"{identifier}#{suffix}"
            if candidate not in taken_protein_ids:
                taken_protein_ids.add(candidate)
                return candidate
        raise RuntimeError(f"too many sequences share the identifier {identifier}")

    def protein_id_for(source: str, label: str, sequence: str) -> int:
        existing = protein_by_sequence.get(sequence)
        if existing is not None:
            return existing
        if SOURCES[source]["id_kind"] == "gene":
            gene, annotation = parse_davis_target(label)
            entry = names.get(gene) or {}
            display = entry.get("name") or gene
            if annotation:
                display = f"{display} ({annotation})"
            identifier = f"DAVIS:{label}"
            accession = entry.get("accession")
        else:
            accession = str(label).strip()
            if not accession or accession.lower() == "nan":
                # 4,333 BindingDB rows carry a sequence with no accession. They
                # are real measurements against a real protein, so they are kept
                # and keyed by the sequence itself rather than discarded.
                accession = None
                entry = {}
                digest = hashlib.sha256(sequence.encode("utf-8")).hexdigest()[:8]
                display = f"Unnamed BindingDB target {digest}"
                identifier = f"BINDINGDB:{digest}"
            else:
                entry = names.get(accession) or {}
                display = entry.get("name") or accession
                identifier = f"UNIPROT:{accession}"
        # One accession can appear with more than one sequence -- BindingDB
        # records isoforms and constructs under the same entry -- and each of
        # those is a target of its own here, so the identifier gets a suffix
        # rather than colliding.
        identifier = unique_protein_identifier(identifier)
        cursor = connection.execute(
            """
            INSERT INTO proteins (chembl_id, name, organism, target_type, uniprot_id, pdb_id, fasta, source)
            VALUES (?, ?, ?, 'SINGLE PROTEIN', ?, NULL, ?, ?)
            """,
            (identifier, display, entry.get("organism"), accession, sequence, source),
        )
        counters[f"{source}_targets_created"] += 1
        protein_by_sequence[sequence] = cursor.lastrowid
        return cursor.lastrowid

    def compound_id_for(source: str, label, smiles: str) -> int:
        existing = compound_by_smiles.get(smiles)
        if existing is not None:
            return existing
        label = str(label).strip()
        prefix = SOURCES[source]["compound_prefix"]
        if label.upper().startswith("CHEMBL"):
            identifier = label.upper()
            known = compound_by_chembl.get(identifier)
            if known is not None:
                compound_by_smiles.setdefault(smiles, known)
                return known
        else:
            if label.endswith(".0"):
                label = label[:-2]
            identifier = f"{prefix}:{label}"
            if identifier in compound_by_chembl:
                known = compound_by_chembl[identifier]
                compound_by_smiles.setdefault(smiles, known)
                return known
        properties = computed_properties(smiles)
        cursor = connection.execute(
            """
            INSERT INTO compounds (
                chembl_id, name, smiles, molecular_weight, alogp, max_phase,
                ro5_violations, chembl_properties_checked, inchikey, source
            ) VALUES (?, NULL, ?, ?, ?, NULL, ?, 0, ?, ?)
            """,
            (
                identifier,
                smiles,
                properties.get("molecular_weight"),
                properties.get("alogp"),
                properties.get("ro5_violations"),
                properties.get("inchikey"),
                source,
            ),
        )
        counters[f"{source}_compounds_created"] += 1
        compound_by_chembl[identifier] = cursor.lastrowid
        compound_by_smiles[smiles] = cursor.lastrowid
        return cursor.lastrowid

    for source, frame in frames.items():
        meta = SOURCES[source]
        print(f"loading {source}: {len(frame)} rows", flush=True)
        smiles_cache = {}
        sequence_cache = {}
        # One row per pair: a pair measured several times keeps its strongest
        # value, the same rule the training dataset applies.
        best: dict[tuple[int, int], tuple[float, str | None]] = {}
        for row in frame.itertuples(index=False):
            raw_smiles = row.X1
            if raw_smiles not in smiles_cache:
                smiles_cache[raw_smiles] = canonical_smiles(raw_smiles)
            smiles = smiles_cache[raw_smiles]
            if not smiles:
                counters[f"{source}_dropped_unparsable_smiles"] += 1
                continue
            raw_sequence = row.X2
            if raw_sequence not in sequence_cache:
                sequence_cache[raw_sequence] = clean_sequence(raw_sequence)
            sequence = sequence_cache[raw_sequence]
            if not sequence:
                counters[f"{source}_dropped_short_sequence"] += 1
                continue
            try:
                value = float(row.Y)
            except (TypeError, ValueError):
                counters[f"{source}_dropped_unusable_value"] += 1
                continue
            if not math.isfinite(value) or value <= 0:
                counters[f"{source}_dropped_unusable_value"] += 1
                continue
            if meta["standard_type"] == "Kd" and value < MIN_MEASURABLE_KD_NM:
                counters[f"{source}_dropped_below_measurable_range"] += 1
                continue
            compound_id = compound_id_for(source, row.ID1, smiles)
            protein_id = protein_id_for(source, row.ID2, sequence)
            key = (compound_id, protein_id)
            annotation = (
                parse_davis_target(row.ID2)[1] if meta["id_kind"] == "gene" else None
            )
            previous = best.get(key)
            # Strongest means the smallest Kd and the largest KIBA score.
            stronger = (
                previous is None
                or (meta["standard_type"] == "Kd" and value < previous[0])
                or (meta["standard_type"] != "Kd" and value > previous[0])
            )
            if stronger:
                best[key] = (value, annotation)
            else:
                counters[f"{source}_duplicate_pair_rows"] += 1

        payload = []
        for (compound_id, protein_id), (value, annotation) in best.items():
            payload.append(
                (
                    compound_id,
                    protein_id,
                    None,
                    meta["assay_description"],
                    "B",
                    None,
                    annotation,
                    meta["standard_type"],
                    "=",
                    value,
                    meta["units"],
                    kd_to_pchembl(value) if meta["standard_type"] == "Kd" else None,
                    source,
                )
            )
        connection.executemany(
            """
            INSERT OR IGNORE INTO activities (
                compound_id, protein_id, assay_chembl_id, assay_description, assay_type,
                assay_organism, variant_mutation, standard_type, standard_relation,
                standard_value, standard_units, pchembl_value, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            payload,
        )
        counters[f"{source}_activities_written"] = len(payload)
        connection.commit()

    connection.commit()
    totals = {
        table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("proteins", "compounds", "activities")
    }
    per_source = {
        row["source"]: row["rows"]
        for row in connection.execute(
            "SELECT COALESCE(source, 'chembl') AS source, COUNT(*) AS rows FROM activities GROUP BY 1 ORDER BY 2 DESC"
        )
    }
    connection.close()

    print("\ncounts after the load:", flush=True)
    for table, count in totals.items():
        print(f"  {table}: {count:,}")
    print("activity rows per source:")
    for source, count in per_source.items():
        print(f"  {source}: {count:,}")
    print("\nwhat happened per source:")
    for key in sorted(counters):
        print(f"  {key}: {counters[key]:,}")


if __name__ == "__main__":
    sys.exit(main())
