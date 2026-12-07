import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = BACKEND_ROOT / "data" / "dti.db"
DEFAULT_OUTPUT = BACKEND_ROOT / "reports" / "evidence_confidence_analysis.json"
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.evidence_confidence import calculate_evidence_confidence


MEASUREMENT_BINS = (
    ("1", lambda count: count == 1),
    ("2", lambda count: count == 2),
    ("3-4", lambda count: 3 <= count <= 4),
    ("5+", lambda count: count >= 5),
)


def _percentage(count, total):
    return round(count * 100 / total, 2) if total else 0.0


def analyze(database_path):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(activities)")
        }
        selected_columns = [
            field for field in (
                "compound_id",
                "protein_id",
                "assay_chembl_id",
                "assay_type",
                "standard_units",
                "pchembl_value",
                "document_year",
                "document_journal",
                "confidence_score",
            )
            if field in columns
        ]
        rows = connection.execute(
            f"""
            SELECT {', '.join(selected_columns)}
            FROM activities
            WHERE pchembl_value IS NOT NULL
            ORDER BY compound_id, protein_id, id
            """
        ).fetchall()
    finally:
        connection.close()

    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["compound_id"], row["protein_id"])].append(row)

    total_pairs = len(grouped)
    measurements = Counter()
    score_histogram = Counter()
    raw_levels = Counter()
    normalized_levels = Counter()
    level_transitions = Counter()
    change_reasons = Counter()
    source_counts = Counter()
    factor_zero = {
        "measurements": Counter(),
        "agreement": Counter(),
        "sources": Counter(),
        "assay_type": Counter(),
        "confidence_score": Counter(),
    }
    score_max = None
    maximum_pair = None

    for pair, activities in grouped.items():
        result = calculate_evidence_confidence(activities, available_fields=columns)
        count = result["n_measurements"]
        measurements[next(label for label, predicate in MEASUREMENT_BINS if predicate(count))] += 1
        score = result["raw_score"]
        score_histogram[min(score // 10, 9)] += 1
        raw_levels[result["raw_level"]] += 1
        normalized_levels[result["level"]] += 1
        if result["raw_level"] != result["level"]:
            level_transitions[f"{result['raw_level']}->{result['level']}"] += 1
            if result["raw_level"] == "high" and "source_unknown" in result["flags"]:
                reason = "High gate applied: source_unknown requires a known source"
            elif "source_unknown" in result["flags"]:
                reason = "confidence_score and source factor excluded; remaining available factors normalized"
            else:
                reason = "confidence_score excluded; remaining available factors normalized"
            change_reasons[reason] += 1
        source_counts[result["n_sources"]] += 1

        components = result["components"]
        if components["measurements"] == 0:
            factor_zero["measurements"]["single_measurement"] += 1
        if components["agreement"] == 0:
            if count <= 1:
                factor_zero["agreement"]["single_measurement_not_evaluable"] += 1
            else:
                factor_zero["agreement"]["weak_or_conflicting_values"] += 1
        if components["sources"] == 0:
            if result["n_sources"] == 0:
                factor_zero["sources"]["publication_journal_unavailable"] += 1
            else:
                factor_zero["sources"]["one_journal_only"] += 1
        if components["assay_type"] == 0:
            factor_zero["assay_type"]["zero_points"] += 1
        if components["confidence_score"] == 0:
            reason = (
                "field_not_available_in_activities_table"
                if "confidence_score" not in columns
                else "field_available_but_score_zero"
            )
            factor_zero["confidence_score"][reason] += 1

        if score_max is None or score > score_max:
            score_max = score
            maximum_pair = pair

    histogram = []
    for bucket in range(10):
        lower = bucket * 10
        upper = lower + 9 if bucket < 9 else 100
        count = score_histogram[bucket]
        histogram.append({
            "range": f"{lower}-{upper}",
            "pairs": count,
            "percentage": _percentage(count, total_pairs),
        })

    measurement_distribution = [
        {
            "measurements": label,
            "pairs": measurements[label],
            "percentage": _percentage(measurements[label], total_pairs),
        }
        for label, _ in MEASUREMENT_BINS
    ]

    source_one = source_counts[1]
    source_multiple = sum(count for n_sources, count in source_counts.items() if n_sources > 1)
    source_missing = source_counts[0]
    return {
        "database": str(database_path),
        "total_pairs": total_pairs,
        "activity_field_availability": {
            "confidence_score": {
                "available": "confidence_score" in columns,
                "field": "confidence_score",
            },
            "document_identifier": {
                "available": any(name in columns for name in ("document_id", "doc_id")),
                "fields_found": [name for name in ("document_id", "doc_id") if name in columns],
            },
            "publication_journal": {
                "available": "document_journal" in columns,
                "pairs_with_missing_journal": source_missing,
            },
            "assay_type": {
                "available": "assay_type" in columns,
                "pairs_with_missing_assay_type": sum(
                    1 for activities in grouped.values()
                    if not any(row["assay_type"] for row in activities)
                ),
            },
        },
        "independent_measurements_per_pair": measurement_distribution,
        "zero_point_factors": {
            factor: dict(reasons)
            for factor, reasons in factor_zero.items()
        },
        "raw_score_histogram": histogram,
        "raw_score_maximum": {
            "score": score_max,
            "pair": {
                "compound_id": maximum_pair[0],
                "protein_id": maximum_pair[1],
            } if maximum_pair else None,
        },
        "current_levels": {
            level: {
                "pairs": raw_levels[level],
                "percentage": _percentage(raw_levels[level], total_pairs),
            }
            for level in ("high", "medium", "low")
        },
        "normalized_levels": {
            level: {
                "pairs": normalized_levels[level],
                "percentage": _percentage(normalized_levels[level], total_pairs),
            }
            for level in ("high", "medium", "low")
        },
        "level_changes": {
            "changed_pairs": sum(level_transitions.values()),
            "transitions": dict(level_transitions),
            "reason_groups": dict(change_reasons),
        },
        "publication_journal_source_counts": {
            "one_source": {
                "pairs": source_one,
                "percentage": _percentage(source_one, total_pairs),
            },
            "more_than_one_source": {
                "pairs": source_multiple,
                "percentage": _percentage(source_multiple, total_pairs),
            },
            "no_source_available": {
                "pairs": source_missing,
                "percentage": _percentage(source_missing, total_pairs),
            },
        },
        "source_unknown_pairs": {
            "pairs": source_missing,
            "percentage": _percentage(source_missing, total_pairs),
        },
        "single_measurement_pairs": {
            "pairs": measurements["1"],
            "percentage": _percentage(measurements["1"], total_pairs),
        },
    }


def print_summary(report):
    print(f"Evidence Confidence diagnostic — {report['total_pairs']:,} pairs\n")
    print("Independent measurements:")
    for item in report["independent_measurements_per_pair"]:
        print(f"  {item['measurements']:>3}: {item['pairs']:>7,} ({item['percentage']:>5.2f}%)")

    print("\nZero-point factors (unavailable/not evaluable vs evidence weakness):")
    labels = {
        "measurements": "Measurements",
        "agreement": "Agreement",
        "sources": "Sources",
        "assay_type": "Assay type",
        "confidence_score": "ChEMBL confidence_score",
    }
    for factor, reasons in report["zero_point_factors"].items():
        detail = ", ".join(f"{reason}={count:,}" for reason, count in reasons.items())
        print(f"  {labels[factor]}: {detail or 'no zero-point pairs'}")

    print(f"\nRaw score maximum: {report['raw_score_maximum']['score']}")
    print("Raw score histogram:")
    for item in report["raw_score_histogram"]:
        print(f"  {item['range']:>5}: {item['pairs']:>7,} ({item['percentage']:>5.2f}%)")
    print("Levels before normalization:")
    for level, item in report["current_levels"].items():
        print(f"  {level:>6}: {item['pairs']:>7,} ({item['percentage']:>5.2f}%)")
    print("Levels after normalization:")
    for level, item in report["normalized_levels"].items():
        print(f"  {level:>6}: {item['pairs']:>7,} ({item['percentage']:>5.2f}%)")
    changes = report["level_changes"]
    print(f"Changed level: {changes['changed_pairs']:,} pairs")
    for reason, count in changes["reason_groups"].items():
        print(f"  {reason}: {count:,}")
    unknown_sources = report["source_unknown_pairs"]
    print(
        f"Pairs with source_unknown: {unknown_sources['pairs']:,} "
        f"({unknown_sources['percentage']:.2f}%)"
    )
    print("Pairs by publication-journal count:")
    for key, label in (
        ("one_source", "one journal"),
        ("more_than_one_source", "multiple journals"),
        ("no_source_available", "no journal available"),
    ):
        item = report["publication_journal_source_counts"][key]
        print(f"  {label}: {item['pairs']:,} ({item['percentage']:.2f}%)")
    print("\nField availability:")
    for field, info in report["activity_field_availability"].items():
        print(f"  {field}: {'available' if info['available'] else 'unavailable'}")


def main():
    parser = argparse.ArgumentParser(description="Diagnose current Evidence Confidence scores.")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    report = analyze(args.database)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print_summary(report)
    print(f"\nJSON report: {args.output}")


if __name__ == "__main__":
    main()
