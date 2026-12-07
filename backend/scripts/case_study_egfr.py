import argparse
import sqlite3
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_DATABASE = BACKEND_ROOT / "data" / "dti.db"
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "case_study_egfr.md"
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.evidence_confidence import calculate_confidence_distribution
from app.services.target_reporting import load_target_report_context

EGFR_CHEMBL_ID = "CHEMBL203"
COMPARISON_COMPOUNDS = (
    ("Gefitinib", "CHEMBL939"),
    ("Erlotinib", "CHEMBL553"),
    ("Lapatinib", "CHEMBL554"),
)


def _format(value, digits=3):
    return "Not available" if value is None else f"{value:.{digits}f}"


def _compound_link(chembl_id):
    return (
        f"[{chembl_id}](https://www.ebi.ac.uk/chembl/compound_report_card/"
        f"{chembl_id}/)"
    )


def _connect(database_path):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def generate_case_study(database_path):
    connection = _connect(database_path)
    try:
        context = load_target_report_context(
            connection, EGFR_CHEMBL_ID, top_limit=20
        )
        if context is None:
            raise ValueError(f"{EGFR_CHEMBL_ID} is not present in the proteins table.")

        protein = context["protein"]
        top_twenty = context["top_compounds"]
        top_levels = {level: 0 for level in ("high", "medium", "low")}
        for item in top_twenty:
            if item["level"] in top_levels:
                top_levels[item["level"]] += 1
        top_single = sum(item["single_measurement"] for item in top_twenty)

        compounds_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(compounds)")
        }
        if not {"id", "chembl_id"}.issubset(compounds_columns):
            raise ValueError("The compounds table is missing its ID columns.")
        name_expression = (
            '"name"' if "name" in compounds_columns else "NULL AS name"
        )
        compounds_by_chembl = {
            row["chembl_id"]: row
            for row in connection.execute(
                f"SELECT id, chembl_id, {name_expression} FROM compounds"
            )
        }
        comparison = []
        for drug_name, chembl_id in COMPARISON_COMPOUNDS:
            compound = compounds_by_chembl.get(chembl_id)
            evidence = (
                context["evidence_by_compound"].get(compound["id"])
                if compound else None
            )
            comparison.append((drug_name, chembl_id, evidence))

        candidates = []
        if "pchembl_value" in {
            row[1] for row in connection.execute("PRAGMA table_info(activities)")
        }:
            ranked = connection.execute(
                """
                SELECT c.id AS compound_id, c.chembl_id, c.name,
                       MAX(a.pchembl_value) AS pchembl_value
                FROM activities a JOIN compounds c ON c.id = a.compound_id
                WHERE a.protein_id = ? AND a.pchembl_value IS NOT NULL
                GROUP BY c.id
                ORDER BY pchembl_value DESC
                """,
                (context["protein_id"],),
            ).fetchall()
            for row in ranked:
                evidence = context["evidence_by_compound"].get(row["compound_id"])
                if (
                    evidence
                    and evidence["level"] == "low"
                    and evidence["single_measurement"]
                    and row["pchembl_value"] >= 10
                ):
                    candidates.append((row, evidence))
                    if len(candidates) == 3:
                        break

        platform_distribution = calculate_confidence_distribution(connection)
        quality = context["quality"]
        top_distribution = ", ".join(
            f"{level.title()}: {top_levels[level]}"
            for level in ("high", "medium", "low")
        )
        comparison_by_name = {
            drug_name.lower(): (chembl_id, evidence)
            for drug_name, chembl_id, evidence in comparison
        }
        lapatinib_entry = comparison_by_name.get("lapatinib")
        lapatinib_outlier_note = ""
        compared_evidence = [
            comparison_by_name.get(name, (None, None))[1]
            for name in ("gefitinib", "erlotinib", "lapatinib")
        ]
        if lapatinib_entry and all(compared_evidence):
            _lapatinib_id, lapatinib_evidence = lapatinib_entry
            gefitinib_evidence = compared_evidence[0]
            erlotinib_evidence = compared_evidence[1]
            n_measurements = lapatinib_evidence["n_measurements"]
            n_outliers = lapatinib_evidence["n_outliers"]
            outlier_percentage = (
                100 * n_outliers / n_measurements if n_measurements else 0
            )
            lapatinib_outlier_note = (
                f"Lapatinib has {n_outliers} of {n_measurements} measurements "
                f"({outlier_percentage:.2f}%) excluded as Tukey outliers "
                "(1.5×IQR). Its score of "
                f"{lapatinib_evidence['score']} versus gefitinib/erlotinib "
                f"({gefitinib_evidence['score']} and "
                f"{erlotinib_evidence['score']}) is due to "
                f"agreement points ({lapatinib_evidence['components']['agreement']} "
                "versus "
                f"{gefitinib_evidence['components']['agreement']}); "
                "outlier exclusion affects agreement calculation only and does not "
                "remove measurements from the data or their display."
            )
        else:
            lapatinib_outlier_note = (
                "The full numerical comparison requires scored pChEMBL pairs for all "
                "three named compounds; missing values are not inferred."
            )
        lines = [
            "# EGFR evidence case study",
            "",
            "## Scope",
            "",
            (
                f"EGFR ({EGFR_CHEMBL_ID}) has **{protein['compound_count']:,} compounds "
                f"linked to the target**, of which **{protein['pchembl_compound_count']:,} "
                "have at least one pChEMBL measurement**. The target has "
                f"**{protein['activity_count']:,} total activity records**, including "
                f"**{protein['pchembl_activity_count']:,} records with pChEMBL**."
            ),
            "Evidence Confidence is calculated only for compound-target pairs with a "
            "pChEMBL measurement; remaining activity records are not scored.",
            (
                f"Among the top {len(top_twenty)} compounds ranked by maximum recorded pChEMBL: "
                f"{top_distribution}; **{top_single}** have a single independent measurement."
            ),
            "",
            "Ranking remains the platform's existing maximum-pChEMBL ordering; this case study "
            "does not reorder compounds by Evidence Confidence.",
            "",
            "## Gefitinib, erlotinib, and lapatinib",
            "",
            "| Compound | Measurements | Sources | IQR | Outliers excluded | Agreement | Score / level | Point breakdown |",
            "|---|---:|---:|---:|---:|---:|---|---|",
        ]
        for drug_name, chembl_id, evidence in comparison:
            if evidence is None:
                lines.append(
                    f"| {drug_name} ({_compound_link(chembl_id)}) | — | — | — | — | — | "
                    "No scored pChEMBL pair | — |"
                )
                continue
            components = evidence["components"]
            outlier_label = (
                "outlier" if evidence["n_outliers"] == 1 else "outliers"
            )
            lines.append(
                f"| {drug_name} ({_compound_link(chembl_id)}) | "
                f"{evidence['n_measurements']} | {evidence['n_sources']} | "
                f"{_format(evidence['pchembl_iqr'])} | "
                f"{evidence['n_outliers']} | "
                f"{components['agreement']}/25 | "
                f"{evidence['score']}/100 ({evidence['level'].title()}) | "
                f"Measurements {components['measurements']}, agreement "
                f"{components['agreement']}, sources {components['sources']}, "
                f"assay type {components['assay_type']} points; "
                f"{evidence['n_outliers']} {outlier_label} excluded by Tukey."
            )

        agreement_examples = [
            f"{drug_name} has IQR {_format(evidence['pchembl_iqr'])}"
            for drug_name, _chembl_id, evidence in comparison
            if evidence is not None
        ]
        lines.extend([
            "",
            "A **High** level reflects the score contributions from measurement volume "
            "and source diversity (with at least two measurements and a known source "
            "required); it is not a claim that measurements are identical. In this snapshot, "
            + "; ".join(agreement_examples)
            + ". The two-independent-measurement and known-source High gate still applies.",
            "",
            lapatinib_outlier_note,
            "",
            "Tukey outliers are measurements beyond 1.5×IQR from the quartile fences. "
            "They are excluded only when calculating agreement; the original measurements "
            "remain in the underlying records and are not removed from display.",
            "",
            "## Exceptional single values (unconfirmed; review source)",
            "",
        ])
        if candidates:
            for row, evidence in candidates:
                compound_label = row["name"]
                compound_reference = _compound_link(row["chembl_id"])
                compound_display = (
                    f"{compound_label} ({compound_reference})"
                    if compound_label and compound_label != row["chembl_id"]
                    else compound_reference
                )
                lines.append(
                    f"- **{compound_display}:** "
                    f"pChEMBL {row['pchembl_value']:.2f}, one independent measurement, "
                    f"score {evidence['score']}/100 (Low). Exceptional value from one "
                    "measurement, unconfirmed; review the original source (possible unit "
                    "or data-entry error)."
                )
        else:
            lines.append(
                "Fewer than three Low, single-measurement values at pChEMBL ≥ 10 were "
                "present; no "
                "additional examples were fabricated."
            )
        lines.extend([
            "",
            "Low confidence here means the platform has insufficient independent "
            "confirmation under its scoring rules; it does **not** establish that the "
            "compound is weak or inactive. A high pChEMBL observation can be important "
            "while remaining unconfirmed by other measurements.",
            "",
            "## Repeatability and source coverage",
            "",
            (
                f"For EGFR, **{quality['single_measurement_percentage']:.2f}%** of scored "
                f"compound-target pairs have one independent measurement and "
                f"**{quality['source_unknown_percentage']:.2f}%** have no known publication "
                "journal source proxy."
            ),
            (
                f"Across the platform, the corresponding percentages are "
                f"**{platform_distribution['single_measurement_percentage']:.2f}%** and "
                f"**{platform_distribution['source_unknown_percentage']:.2f}%**."
            ),
            "",
            (
                f"At EGFR, {protein['pchembl_compound_count']:,} of "
                f"{protein['compound_count']:,} target-linked compounds have pChEMBL; "
                f"{protein['pchembl_activity_count']:,} of {protein['activity_count']:,} "
                "activity records carry pChEMBL. The platform-level rates above use "
                "scored compound-target pairs (those with pChEMBL)."
            ),
            "",
            "## What this analysis does not prove",
            "",
            "This descriptive analysis does not establish compound effectiveness, clinical "
            "benefit, causality, or prospective prediction performance. It does not show "
            "that the top-ranked compound is a drug candidate, and it does not demonstrate "
            "that any molecule is inactive. It reports transparency about recorded "
            "experimental evidence only.",
            "",
            "## Reproducibility",
            "",
            "Run `python scripts/case_study_egfr.py` from the backend directory. The script "
            "reads `data/dti.db`, groups activities by compound and target, applies the "
            "platform's current independent-measurement and Evidence Confidence rules, "
            "ranks compounds by the same maximum pChEMBL value used by the API, and writes "
            "this Markdown file. The database does not record a ChEMBL release in this "
            "snapshot; no release was inferred.",
            "",
            "## ملخص بالعربية",
            "",
            (
                f"يعرض هذا التحليل بيانات EGFR المسجلة في المنصة: "
                f"{protein['compound_count']:,} مركّبًا مرتبطًا بالهدف، منها "
                f"{protein['pchembl_compound_count']:,} لها قياس pChEMBL، و"
                f"{protein['activity_count']:,} سجل نشاط، منها "
                f"{protein['pchembl_activity_count']:,} لها pChEMBL. تُحسب درجة الثقة "
                "للأزواج ذات قياس pChEMBL فقط؛ وهي تصف جودة الدليل وتكراره لا فعالية المركّب."
            ),
            "",
        ])
        return "\n".join(lines)
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(
        description="Generate the reproducible EGFR evidence case study."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    markdown = generate_case_study(args.database)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown, encoding="utf-8")
    print(f"Case study written to {args.output}")


if __name__ == "__main__":
    main()
