import argparse
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.evidence_confidence import calculate_evidence_confidence

DEFAULT_DATABASE = BACKEND_ROOT / "data" / "dti.db"
KNOWN_COMPOUNDS = ("CHEMBL939", "CHEMBL553", "CHEMBL554")
KNOWN_TARGET = "CHEMBL203"


def load_pairs(database_path):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(activities)")
    }
    fields = [
        "compound_id",
        "protein_id",
    ]
    fields.extend(
        field for field in (
            "assay_chembl_id",
            "assay_type",
            "standard_units",
            "pchembl_value",
            "document_year",
            "document_journal",
            "confidence_score",
        )
        if field in columns
    )
    rows = connection.execute(
        f"""
        SELECT {', '.join('a.' + field for field in fields)},
               c.chembl_id AS compound_chembl_id,
               p.chembl_id AS target_chembl_id
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE a.pchembl_value IS NOT NULL
        ORDER BY a.compound_id, a.protein_id, a.id
        """
    ).fetchall()
    connection.close()

    grouped = defaultdict(list)
    identifiers = {}
    for row in rows:
        pair = (row["compound_id"], row["protein_id"])
        grouped[pair].append(row)
        identifiers[pair] = (
            row["compound_chembl_id"],
            row["target_chembl_id"],
        )
    results = {
        pair: calculate_evidence_confidence(activities, available_fields=columns)
        for pair, activities in grouped.items()
    }
    return results, identifiers, columns


def print_pair(compound, target, result):
    print(
        f"{compound} / {target}: {result['score']}/100 {result['level']} "
        f"(raw {result['raw_score']}; measurements={result['n_measurements']}; "
        f"sources={result['n_sources']}; available max={result['available_factor_maximum']})"
    )
    print(
        f"  pChEMBL: min={result['pchembl_min']} max={result['pchembl_max']} "
        f"median={result['pchembl_median']:.3f}" if result["pchembl_median"] is not None
        else "  pChEMBL: values unavailable"
    )
    print(f"  flags: {', '.join(result['flags']) if result['flags'] else 'none'}")
    for reason in result["reasons"]:
        print(f"  - {reason}")


def print_known_pairs(database_path, results):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    for compound_chembl_id in KNOWN_COMPOUNDS:
        compound = connection.execute(
            "SELECT id, chembl_id FROM compounds WHERE chembl_id = ?",
            (compound_chembl_id,),
        ).fetchone()
        target = connection.execute(
            "SELECT id, chembl_id FROM proteins WHERE chembl_id = ?",
            (KNOWN_TARGET,),
        ).fetchone()
        print(f"\nKnown pair: {compound_chembl_id} / {KNOWN_TARGET}")
        if not compound:
            print(f"  {compound_chembl_id} is not present in the platform compound table.")
            continue
        if not target:
            print(f"  {KNOWN_TARGET} is not present in the platform target table.")
            continue
        pair = (compound["id"], target["id"])
        result = results.get(pair)
        if result is None:
            has_activity = connection.execute(
                "SELECT COUNT(*) FROM activities WHERE compound_id = ? AND protein_id = ?",
                pair,
            ).fetchone()[0]
            if has_activity:
                print("  Pair exists, but has no activity with pChEMBL; no score is computed.")
            else:
                print("  No activity pair is present; no score is computed.")
            continue
        print_pair(compound["chembl_id"], target["chembl_id"], result)
    connection.close()


def main():
    parser = argparse.ArgumentParser(
        description="Print random Evidence Confidence examples and selected EGFR pairs."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sample-size", type=int, default=5)
    args = parser.parse_args()

    results, identifiers, _ = load_pairs(args.database)
    by_level = defaultdict(list)
    for pair, result in results.items():
        by_level[result["level"]].append(pair)

    rng = random.Random(args.seed)
    for level in ("high", "medium", "low"):
        available = by_level[level]
        sample = rng.sample(available, min(args.sample_size, len(available)))
        print(f"\n{level.upper()} examples ({len(sample)} of {len(available)} pairs):")
        for pair in sample:
            compound, target = identifiers[pair]
            result = results[pair]
            print_pair(compound, target, result)
            if result["single_measurement"] and result["level"] == "high":
                print("  REVIEW: invalid state — a single measurement was classified High.")
            if "source_unknown" in result["flags"] and result["level"] == "high":
                print("  REVIEW: invalid state — High was assigned without a known source.")
            if result["score"] >= 70 and result["level"] != "high":
                print("  NOTE: the High gate applied; inspect its measurement/source requirements above.")
            if result["level"] == "high" and result["components"]["agreement"] == 0:
                print(
                    "  REVIEW: High despite zero agreement points; inspect the reported pChEMBL range."
                )

    print_known_pairs(args.database, results)


if __name__ == "__main__":
    main()
