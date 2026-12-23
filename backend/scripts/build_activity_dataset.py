"""Merge and clean every measured affinity source into one labelled dataset.

The ChEMBL snapshot alone cannot support a cold-target evaluation: almost every
target in it is recorded as nearly all active or nearly all inactive, so a
held-out target has no class mix to rank. DAVIS and BindingDB_Kd fix that. DAVIS
is a near-complete 68 x 379 compound-target matrix, so every one of its targets
carries both binders and non-binders, and BindingDB_Kd adds about a thousand
more targets with a wide affinity spread.

All three sources are reduced to one scale, -log10 molar affinity:

* ChEMBL stores pChEMBL directly.
* DAVIS and BindingDB_Kd store Kd in nM, so pKd = 9 - log10(Kd).

Cleaning, in order:

1. Parse every SMILES with RDKit and keep its canonical form; unparsable rows
   are dropped and counted.
2. Strip FASTA headers, uppercase, and require a minimum run of standard amino
   acids; rows whose target sequence fails are dropped and counted.
3. Drop non-positive and non-finite affinities, which cannot be log-scaled.
4. Key every pair by (canonical SMILES, cleaned sequence) so the same molecule
   written two ways, or the same protein listed under two accessions, collapses
   into one pair rather than appearing as several.
5. Collapse duplicate measurements of a pair to its strongest value, matching
   the rule the single-source script already used.

Labels follow the censoring convention of the assays themselves. A Kd reported
at exactly 10,000 nM is how DAVIS and BindingDB record "no binding detected at
the highest concentration tested": 18,343 DAVIS rows and 22,184 BindingDB rows
sit on that floor. That is pKd 5.0 exactly, so inactive is pKd <= 5.0 rather
than < 5.0, otherwise every censored non-binder would be discarded as
ambiguous. Active stays at >= 6.0 and the open interval between them is
excluded.

Output: data/processed/activity_dataset.csv plus a cleaning report beside it.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
DB_PATH = ROOT / "data" / "dti.db"
TDC_DIR = ROOT / "data" / "tdc"
OUTPUT_PATH = REPO_ROOT / "data" / "processed" / "activity_dataset.csv"
REPORT_PATH = REPO_ROOT / "reports" / "activity_dataset_cleaning.json"

ACTIVE_THRESHOLD = 6.0
INACTIVE_THRESHOLD = 5.0
MIN_SEQUENCE_LENGTH = 20
AA = set("ACDEFGHIKLMNPQRSTVWY")

# KIBA is deliberately absent: its score is a fused, rescaled quantity, not a
# -log10 molar affinity, so it cannot share these thresholds.
TDC_SOURCES = {
    "davis": {"file": "davis.tab", "scale": "Kd_nM"},
    "bindingdb_kd": {"file": "bindingdb_kd.tab", "scale": "Kd_nM"},
}


def clean_sequence(value) -> str | None:
    """Strip FASTA headers and keep the sequence if it is long enough."""
    joined = "".join(
        line.strip().upper()
        for line in str(value or "").splitlines()
        if line.strip() and not line.startswith(">")
    )
    standard = "".join(char for char in joined if char in AA)
    if len(standard) < MIN_SEQUENCE_LENGTH:
        return None
    return joined


def canonical_smiles(value) -> str | None:
    molecule = Chem.MolFromSmiles(str(value or "").strip())
    if molecule is None:
        return None
    return Chem.MolToSmiles(molecule)


def affinity_from(value, scale: str) -> float | None:
    """Return -log10 molar affinity, or None when the value cannot be scaled."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    if scale == "pchembl":
        return number
    if number <= 0:
        return None
    return 9.0 - math.log10(number)


def read_chembl(counters: Counter):
    if not DB_PATH.is_file():
        print(f"skipping ChEMBL: {DB_PATH} is absent", flush=True)
        return []
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        """
        SELECT c.smiles AS smiles, p.fasta AS fasta, MAX(a.pchembl_value) AS affinity
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE a.pchembl_value IS NOT NULL
          AND c.smiles IS NOT NULL AND c.smiles != ''
          AND p.fasta IS NOT NULL AND p.fasta != ''
        GROUP BY c.id, p.id
        """
    ).fetchall()
    connection.close()
    counters["chembl_rows_read"] = len(rows)
    return [("chembl", row["smiles"], row["fasta"], row["affinity"], "pchembl") for row in rows]


def read_tdc(name: str, meta: dict, counters: Counter):
    path = TDC_DIR / meta["file"]
    if not path.is_file():
        print(f"skipping {name}: {path} is absent", flush=True)
        return []
    frame = pd.read_csv(path, sep="\t").drop_duplicates()
    required = {"X1", "X2", "Y"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Unexpected schema in {path}: {frame.columns.tolist()}")
    counters[f"{name}_rows_read"] = len(frame)
    return [
        (name, row.X1, row.X2, row.Y, meta["scale"])
        for row in frame.itertuples(index=False)
    ]


def build(records, counters: Counter):
    """Canonicalize, validate and collapse every record into one pair per key."""
    smiles_cache: dict[str, str | None] = {}
    sequence_cache: dict[str, str | None] = {}
    best: dict[tuple[str, str], dict] = {}

    for source, raw_smiles, raw_sequence, raw_affinity, scale in records:
        raw_smiles = str(raw_smiles).strip().strip('"')
        raw_sequence = str(raw_sequence).strip().strip('"')
        if raw_smiles not in smiles_cache:
            smiles_cache[raw_smiles] = canonical_smiles(raw_smiles)
        smiles = smiles_cache[raw_smiles]
        if smiles is None:
            counters["dropped_unparsable_smiles"] += 1
            continue
        if raw_sequence not in sequence_cache:
            sequence_cache[raw_sequence] = clean_sequence(raw_sequence)
        sequence = sequence_cache[raw_sequence]
        if sequence is None:
            counters["dropped_invalid_sequence"] += 1
            continue
        affinity = affinity_from(raw_affinity, scale)
        if affinity is None:
            counters["dropped_unscalable_affinity"] += 1
            continue

        key = (smiles, sequence)
        existing = best.get(key)
        if existing is None:
            best[key] = {
                "smiles": smiles,
                "sequence": sequence,
                "affinity": affinity,
                "sources": {source},
                "measurements": 1,
            }
            continue
        counters["duplicate_pair_measurements"] += 1
        existing["measurements"] += 1
        existing["sources"].add(source)
        if affinity > existing["affinity"]:
            # Keep the strongest measurement, the same rule the single-source
            # script used when a pair was measured more than once.
            if (existing["affinity"] <= INACTIVE_THRESHOLD) != (affinity <= INACTIVE_THRESHOLD):
                counters["pairs_whose_label_changed_on_merge"] += 1
            existing["affinity"] = affinity

    rows = []
    for entry in best.values():
        affinity = entry["affinity"]
        if affinity >= ACTIVE_THRESHOLD:
            label = 1
        elif affinity <= INACTIVE_THRESHOLD:
            label = 0
        else:
            counters["excluded_ambiguous_band"] += 1
            continue
        rows.append(
            {
                "smiles": entry["smiles"],
                "sequence": entry["sequence"],
                "affinity": round(affinity, 6),
                "label": label,
                "sources": "|".join(sorted(entry["sources"])),
                "measurements": entry["measurements"],
            }
        )
    return pd.DataFrame(rows)


def target_census(frame: pd.DataFrame, min_rows=30, min_minority_share=0.15):
    """How many targets carry a usable mix of both classes."""
    rankable = 0
    for _, group in frame.groupby("sequence", sort=False):
        if len(group) < min_rows:
            continue
        positives = int(group["label"].sum())
        minority = min(positives, len(group) - positives)
        if minority / len(group) >= min_minority_share:
            rankable += 1
    return {
        "minimum_rows": min_rows,
        "minimum_minority_share": min_minority_share,
        "targets_total": int(frame["sequence"].nunique()),
        "targets_rankable": rankable,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()

    counters: Counter = Counter()
    records = read_chembl(counters)
    for name, meta in TDC_SOURCES.items():
        records += read_tdc(name, meta, counters)
    print(f"records read: {len(records)}", flush=True)

    frame = build(records, counters)
    frame = frame.sort_values(["sequence", "smiles"]).reset_index(drop=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False)

    per_source = {
        source: int((frame["sources"].str.contains(source)).sum())
        for source in sorted({part for value in frame["sources"] for part in value.split("|")})
    }
    report = {
        "output": str(args.output.relative_to(REPO_ROOT)),
        "sources": {
            "chembl": "backend/data/dti.db activity records, pChEMBL scale",
            **{
                name: f"backend/data/tdc/{meta['file']}, {meta['scale']} converted to pKd"
                for name, meta in TDC_SOURCES.items()
            },
        },
        "excluded_sources": {
            "kiba": "KIBA score is a fused rescaled quantity, not a -log10 molar affinity, "
                    "so it cannot share the pKd thresholds."
        },
        "labelling": {
            "active": f"affinity >= {ACTIVE_THRESHOLD}",
            "inactive": f"affinity <= {INACTIVE_THRESHOLD}",
            "excluded": f"{INACTIVE_THRESHOLD} < affinity < {ACTIVE_THRESHOLD}",
            "censoring_note": (
                "A Kd reported at exactly 10,000 nM is the assays' 'no binding detected' "
                "floor and maps to pKd 5.0, so the inactive rule is inclusive at 5.0."
            ),
        },
        "cleaning": {
            "records_read": len(records),
            **{key: int(value) for key, value in sorted(counters.items())},
            "pairs_after_merge": int(len(frame)),
        },
        "dataset": {
            "rows": int(len(frame)),
            "positives": int(frame["label"].sum()),
            "positive_rate": float(frame["label"].mean()),
            "unique_compounds": int(frame["smiles"].nunique()),
            "unique_targets": int(frame["sequence"].nunique()),
            "rows_per_source": per_source,
        },
        "target_census": target_census(frame),
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["cleaning"], indent=2), flush=True)
    print(json.dumps(report["dataset"], indent=2), flush=True)
    print(json.dumps(report["target_census"], indent=2), flush=True)


if __name__ == "__main__":
    main()
