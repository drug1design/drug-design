from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote

from app.evidence_confidence_config import EVIDENCE_CONFIDENCE_CONFIG
from app.services.evidence_confidence import calculate_evidence_confidence

_PROTEIN_FIELDS = (
    "chembl_id",
    "name",
    "organism",
    "target_type",
    "uniprot_id",
    "pdb_id",
)
_ACTIVITY_FIELDS = (
    "compound_id",
    "protein_id",
    "assay_chembl_id",
    "assay_type",
    "standard_units",
    "pchembl_value",
    "document_year",
    "document_journal",
    "confidence_score",
    "assay_description",
)

_TEXT = {
    "en": {
        "pchembl_scope_note": (
            "Evidence Confidence is calculated only for compound-target pairs with a "
            "pChEMBL measurement; remaining activity records are not scored."
        ),
        "exceptional_single_value_reason": (
            "Exceptional value from one measurement, unconfirmed; review the original "
            "source (possible unit or data-entry error)."
        ),
        "limitations": [
            "Evidence Confidence measures evidence quality and repeatability, not compound effectiveness.",
            "Publication journal is an approximate source proxy; separate documents in one journal may be counted as one source.",
            "Agreement uses IQR for five or more independent measurements; smaller samples retain the full pChEMBL range.",
            "Data are provided for research purposes only and are not clinical advice.",
        ],
        "egfr_assay_note": (
            "The EGFR target in ChEMBL combines measurements from different mutations "
            "and cell lines; this may explain some measurement variability."
        ),
    },
    "ar": {
        "pchembl_scope_note": (
            "درجة الثقة تُحسب فقط للأزواج التي لها قياس pChEMBL؛ بقية السجلات لا تُقيَّم."
        ),
        "exceptional_single_value_reason": (
            "قيمة استثنائية بقياس واحد وغير مؤكَّدة؛ تحتاج مراجعة المصدر الأصلي "
            "(قد تكون خطأ وحدات أو إدخال)"
        ),
        "limitations": [
            "تقيس درجة الثقة جودة الدليل وتكراره، لا فعالية المركّب.",
            "المجلة مؤشر تقريبي للمصدر؛ وقد تُحسب مستندات مختلفة في المجلة نفسها مصدرًا واحدًا.",
            "يُحسب الاتفاق باستخدام IQR عند خمسة قياسات مستقلة فأكثر؛ وتستخدم العينات الأصغر مدى pChEMBL الكامل.",
            "البيانات لأغراض البحث فقط وليست نصيحة سريرية.",
        ],
        "egfr_assay_note": (
            "يجمع هدف EGFR في ChEMBL قياسات من طفرات وخطوط خلوية مختلفة، "
            "وقد يفسر ذلك بعض تفاوت القياسات."
        ),
    },
}


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        row[1]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }


def _select_field(field: str, available: set[str]) -> str:
    return f'"{field}"' if field in available else f'NULL AS "{field}"'


def _percentage(count: int, total: int) -> float:
    return round(count * 100 / total, 2) if total else 0.0


def load_target_report_context(
    connection: sqlite3.Connection,
    target_id: str,
    top_limit: int = 15,
) -> dict[str, Any] | None:
    target_id = unquote(target_id).strip().upper()
    protein_columns = _table_columns(connection, "proteins")
    protein_fields = ", ".join(
        _select_field(field, protein_columns) for field in _PROTEIN_FIELDS
    )
    protein = connection.execute(
        f"SELECT id, {protein_fields} FROM proteins WHERE UPPER(chembl_id) = ?",
        (target_id,),
    ).fetchone()
    if not protein:
        return None

    activity_columns = _table_columns(connection, "activities")
    activity_count = 0
    compound_count = 0
    pchembl_activity_count = 0
    pchembl_compound_count = 0
    if "protein_id" in activity_columns:
        activity_count = connection.execute(
            "SELECT COUNT(*) FROM activities WHERE protein_id = ?",
            (protein["id"],),
        ).fetchone()[0]
        if "pchembl_value" in activity_columns:
            pchembl_activity_count = connection.execute(
                """
                SELECT COUNT(*) FROM activities
                WHERE protein_id = ? AND pchembl_value IS NOT NULL
                """,
                (protein["id"],),
            ).fetchone()[0]
            if "compound_id" in activity_columns:
                pchembl_compound_count = connection.execute(
                    """
                    SELECT COUNT(DISTINCT compound_id) FROM activities
                    WHERE protein_id = ? AND pchembl_value IS NOT NULL
                    """,
                    (protein["id"],),
                ).fetchone()[0]
        if "compound_id" in activity_columns:
            compound_count = connection.execute(
                "SELECT COUNT(DISTINCT compound_id) FROM activities WHERE protein_id = ?",
                (protein["id"],),
            ).fetchone()[0]

    selected_activity_fields = ", ".join(
        _select_field(field, activity_columns) for field in _ACTIVITY_FIELDS
    )
    activity_rows = []
    if "protein_id" in activity_columns:
        activity_rows = connection.execute(
            f"SELECT {selected_activity_fields} FROM activities WHERE protein_id = ?",
            (protein["id"],),
        ).fetchall()

    by_compound: dict[int, list[sqlite3.Row]] = defaultdict(list)
    if "compound_id" in activity_columns and "pchembl_value" in activity_columns:
        for row in activity_rows:
            if row["compound_id"] is not None and row["pchembl_value"] is not None:
                by_compound[int(row["compound_id"])].append(row)

    evidence_by_compound = {
        compound_id: calculate_evidence_confidence(
            rows, available_fields=activity_columns
        )
        for compound_id, rows in by_compound.items()
    }
    distribution = Counter(
        evidence["level"] for evidence in evidence_by_compound.values()
    )
    scored_pairs = len(evidence_by_compound)
    single_measurement_pairs = sum(
        evidence["single_measurement"]
        for evidence in evidence_by_compound.values()
    )
    source_unknown_pairs = sum(
        "source_unknown" in evidence["flags"]
        for evidence in evidence_by_compound.values()
    )

    top_compounds = []
    compounds_columns = _table_columns(connection, "compounds")
    can_rank = (
        "protein_id" in activity_columns
        and "compound_id" in activity_columns
        and "pchembl_value" in activity_columns
        and "id" in compounds_columns
    )
    if can_rank:
        compound_fields = ", ".join(
            f'c."{field}"' if field in compounds_columns
            else f'NULL AS "{field}"'
            for field in ("chembl_id", "name")
        )
        rows = connection.execute(
            f"""
            SELECT c.id AS compound_id, {compound_fields},
                   MAX(a.pchembl_value) AS pchembl_value
            FROM activities a JOIN compounds c ON c.id = a.compound_id
            WHERE a.protein_id = ? AND a.pchembl_value IS NOT NULL
            GROUP BY c.id
            ORDER BY pchembl_value DESC
            LIMIT ?
            """,
            (protein["id"], max(0, top_limit)),
        ).fetchall()
        for rank, row in enumerate(rows, start=1):
            evidence = evidence_by_compound.get(row["compound_id"])
            top_compounds.append({
                "rank": rank,
                "compound_chembl_id": row["chembl_id"],
                "compound_name": row["name"],
                "pchembl_value": row["pchembl_value"],
                "score": evidence["score"] if evidence else None,
                "level": evidence["level"] if evidence else None,
                "n_measurements": evidence["n_measurements"] if evidence else 0,
                "n_sources": evidence["n_sources"] if evidence else 0,
                "pchembl_iqr": evidence["pchembl_iqr"] if evidence else None,
                "single_measurement": (
                    evidence["single_measurement"] if evidence else False
                ),
                "source_unknown": (
                    "source_unknown" in evidence["flags"] if evidence else True
                ),
                "exceptional_single_value": (
                    "exceptional_single_value" in evidence["flags"] if evidence else False
                ),
                "n_outliers": evidence["n_outliers"] if evidence else 0,
            })

    years = []
    assay_types = Counter()
    has_assay_description = "assay_description" in activity_columns
    for row in activity_rows:
        year = row["document_year"]
        if year is not None:
            try:
                years.append(int(year))
            except (TypeError, ValueError):
                pass
        assay_type = row["assay_type"]
        if assay_type is not None and str(assay_type).strip():
            assay_types[str(assay_type).strip()] += 1

    exceptional_single_values = []
    if can_rank:
        compound_fields = ", ".join(
            f'c."{field}"' if field in compounds_columns
            else f'NULL AS "{field}"'
            for field in ("chembl_id", "name")
        )
        rows = connection.execute(
            f"""
            SELECT c.id AS compound_id, {compound_fields},
                   MAX(a.pchembl_value) AS pchembl_value
            FROM activities a JOIN compounds c ON c.id = a.compound_id
            WHERE a.protein_id = ? AND a.pchembl_value >= 10
            GROUP BY c.id
            ORDER BY pchembl_value DESC
            """,
            (protein["id"],),
        ).fetchall()
        for row in rows:
            evidence = evidence_by_compound.get(row["compound_id"])
            if evidence and "exceptional_single_value" in evidence["flags"]:
                exceptional_single_values.append({
                    "compound_chembl_id": row["chembl_id"],
                    "compound_name": row["name"],
                    "pchembl_value": row["pchembl_value"],
                    "score": evidence["score"],
                    "level": evidence["level"],
                    "n_measurements": evidence["n_measurements"],
                })

    return {
        "protein_id": protein["id"],
        "protein": {
            "chembl_id": protein["chembl_id"],
            "name": protein["name"] or protein["chembl_id"],
            "organism": protein["organism"],
            "target_type": protein["target_type"],
            "uniprot_id": protein["uniprot_id"],
            "pdb_id": protein["pdb_id"],
            "compound_count": compound_count,
            "activity_count": activity_count,
            "pchembl_compound_count": pchembl_compound_count,
            "pchembl_activity_count": pchembl_activity_count,
        },
        "top_compounds": top_compounds,
        "quality": {
            "total_scored_pairs": scored_pairs,
            "high": distribution["high"],
            "medium": distribution["medium"],
            "low": distribution["low"],
            "single_measurement_pairs": single_measurement_pairs,
            "single_measurement_percentage": _percentage(
                single_measurement_pairs, scored_pairs
            ),
            "source_unknown_pairs": source_unknown_pairs,
            "source_unknown_percentage": _percentage(
                source_unknown_pairs, scored_pairs
            ),
        },
        "data_gaps": {
            "exceptional_single_values": exceptional_single_values,
            "year_range": [min(years), max(years)] if years else None,
            "assay_types": [
                {"type": assay_type, "count": count}
                for assay_type, count in sorted(assay_types.items())
            ],
        },
        "has_assay_description": has_assay_description,
        "evidence_by_compound": evidence_by_compound,
    }


def build_target_report(
    connection: sqlite3.Connection,
    target_id: str,
    lang: str = "en",
    chembl_version: str | None = None,
    chembl_download_date: str | None = None,
) -> dict[str, Any] | None:
    language = lang if lang in _TEXT else "en"
    context = load_target_report_context(connection, target_id)
    if context is None:
        return None

    return {
        "language": language,
        "target": context["protein"],
        "top_compounds": context["top_compounds"],
        "quality": context["quality"],
        "data_gaps": context["data_gaps"],
        "pchembl_scope_note": _TEXT[language]["pchembl_scope_note"],
        "exceptional_single_value_reason": (
            _TEXT[language]["exceptional_single_value_reason"]
        ),
        "mutation_context_note": (
            _TEXT[language]["egfr_assay_note"]
            if context["has_assay_description"]
            and context["protein"]["chembl_id"] == "CHEMBL203"
            else None
        ),
        "limitations": _TEXT[language]["limitations"],
        "provenance": {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_source": "ChEMBL",
            "chembl_version": chembl_version or None,
            "chembl_download_date": chembl_download_date or None,
            "evidence_confidence_formula_version": (
                EVIDENCE_CONFIDENCE_CONFIG["formula_version"]
            ),
            "data_license": "CC BY-SA 3.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/3.0/",
            "source_url": "https://chembl.gitbook.io/chembl-interface-documentation/about.md",
        },
    }
