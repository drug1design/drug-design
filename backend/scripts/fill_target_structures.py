"""Give every protein target a representative PDB structure, and a name.

The targets loaded from DAVIS, BindingDB and KIBA arrive with a sequence and
(usually) a UniProt accession, but with no structure, so their cards on the
site show "No PDB structure available" where the ChEMBL targets show a 3D
viewer. ChEMBL carried a PDB cross-reference per target; UniProt carries the
same cross-references for every accession, so this script fetches them and
stores one representative entry per target:

* the X-ray structure with the best (lowest) resolution, when there is one,
* else the best-resolution structure of any method,
* else the first cross-reference UniProt lists.

While it has the entry it also fills in a missing protein name or organism, so
a target that was stored under its accession gets its scientific name.

Everything fetched is cached in ``data/uniprot_target_structures.json`` so a
rerun, or a run with ``--offline``, needs no network.

    python scripts/fill_target_structures.py
    python scripts/fill_target_structures.py --offline
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from import_affinity_sources import (  # noqa: E402
    UNIPROT_BATCH,
    _entry_name,
    fetch_uniprot,
)

DB_PATH = ROOT / "data" / "dti.db"
STRUCTURE_CACHE = ROOT / "data" / "uniprot_target_structures.json"

# UniProt spells the method of a PDB cross-reference in a handful of ways; the
# order below is how much of the fold a structure usually pins down.
ACCESSION = re.compile(r"^[A-Z][A-Z0-9]{5,9}$")


def lookup_key(stored: str) -> str | None:
    """The accession to ask UniProt about, out of what the source stored.

    A few BindingDB rows name several accessions at once
    ("P0DP25,P0DP24,P0DP23", the three genes that encode calmodulin); they are
    one protein, so the first one answers for all of them.
    """
    for token in str(stored or "").replace(";", ",").split(","):
        token = token.strip().upper()
        if ACCESSION.match(token):
            return token
    return None

METHOD_RANK = {"X-RAY": 0, "NMR": 1, "EM": 2, "NEUTRON": 3, "OTHER": 4, "MODEL": 5, "PREDICTED": 6}


def parse_resolution(value: str | None) -> float:
    """Return the resolution in angstrom, or infinity when there is none."""
    text = (value or "").replace("A", "").strip()
    try:
        return float(text)
    except ValueError:
        return float("inf")


def pick_structure(cross_references) -> str | None:
    """Pick one representative PDB id out of a UniProt entry's references."""
    candidates = []
    for xref in cross_references or []:
        if xref.get("database") != "PDB" or not xref.get("id"):
            continue
        properties = {item.get("key"): item.get("value") for item in xref.get("properties") or []}
        method = (properties.get("Method") or "OTHER").upper()
        candidates.append(
            (
                METHOD_RANK.get(method, METHOD_RANK["OTHER"]),
                parse_resolution(properties.get("Resolution")),
                xref["id"],
            )
        )
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][2]


def load_cache() -> dict:
    if STRUCTURE_CACHE.is_file():
        try:
            return json.loads(STRUCTURE_CACHE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_cache(cache: dict) -> None:
    STRUCTURE_CACHE.write_text(
        json.dumps(cache, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def resolve(accessions, offline: bool) -> dict:
    """Return {accession: {pdb_id, name, organism}}, fetching what is missing."""
    cache = load_cache()
    missing = sorted(a for a in accessions if a not in cache)
    if offline:
        if missing:
            print(f"offline: {len(missing)} accessions stay without a structure", flush=True)
        return cache
    for start in range(0, len(missing), UNIPROT_BATCH):
        batch = missing[start : start + UNIPROT_BATCH]
        query = " OR ".join(f"accession:{value}" for value in batch)
        payload = fetch_uniprot(
            query,
            "accession,protein_name,organism_name,xref_pdb",
            len(batch) * 2,
        )
        if payload is None:
            # A failed batch is left out of the cache so a rerun retries it.
            print(f"  accessions {start + len(batch)}/{len(missing)} (batch failed)", flush=True)
            continue
        structures = 0
        for entry in payload.get("results", []):
            accession = entry.get("primaryAccession")
            if accession not in batch:
                continue
            pdb_id = pick_structure(entry.get("uniProtKBCrossReferences"))
            structures += bool(pdb_id)
            cache[accession] = {
                "pdb_id": pdb_id,
                "name": _entry_name(entry),
                "organism": (entry.get("organism") or {}).get("scientificName"),
            }
        for accession in batch:
            cache.setdefault(accession, {"pdb_id": None, "name": None, "organism": None})
        save_cache(cache)
        print(
            f"  accessions {start + len(batch)}/{len(missing)} ({structures} with a structure)",
            flush=True,
        )
    return cache


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DB_PATH)
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Do not call UniProt; use only what the cache already holds.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Look up every accession again, including targets that already have a structure.",
    )
    args = parser.parse_args()

    if not args.database.is_file():
        print(f"database not found: {args.database}", file=sys.stderr)
        return 1

    connection = sqlite3.connect(args.database)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """
        SELECT chembl_id, uniprot_id, name, organism, pdb_id
        FROM proteins
        WHERE uniprot_id IS NOT NULL AND TRIM(uniprot_id) != ''
        """
    ).fetchall()
    wanted = [
        row
        for row in rows
        if args.refresh or not (row["pdb_id"] or "").strip() or not (row["organism"] or "").strip()
    ]
    accessions = sorted({key for row in wanted if (key := lookup_key(row["uniprot_id"]))})
    print(f"{len(rows)} targets carry an accession; {len(accessions)} need a lookup", flush=True)

    cache = resolve(accessions, offline=args.offline)

    structures = names = organisms = 0
    for row in wanted:
        entry = cache.get(lookup_key(row["uniprot_id"]) or "")
        if not entry:
            continue
        updates = {}
        if entry.get("pdb_id") and (args.refresh or not (row["pdb_id"] or "").strip()):
            updates["pdb_id"] = entry["pdb_id"]
        if entry.get("organism") and not (row["organism"] or "").strip():
            updates["organism"] = entry["organism"]
        # A target stored under its accession keeps that identifier as a name
        # until UniProt gives a real one.
        placeholder = (row["name"] or "").strip() in {
            "",
            row["chembl_id"],
            row["uniprot_id"].strip(),
        } or (row["name"] or "").startswith(("UNIPROT:", "BINDINGDB:"))
        if entry.get("name") and placeholder:
            updates["name"] = entry["name"]
        if not updates:
            continue
        structures += "pdb_id" in updates
        names += "name" in updates
        organisms += "organism" in updates
        assignments = ", ".join(f"{column} = ?" for column in updates)
        connection.execute(
            f"UPDATE proteins SET {assignments} WHERE chembl_id = ?",
            (*updates.values(), row["chembl_id"]),
        )
    connection.commit()

    total, with_structure = connection.execute(
        "SELECT COUNT(*), SUM(pdb_id IS NOT NULL AND TRIM(pdb_id) != '') FROM proteins"
    ).fetchone()
    connection.close()
    print(
        f"filled {structures} structures, {names} names and {organisms} organisms; "
        f"{with_structure}/{total} targets now show a structure",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
