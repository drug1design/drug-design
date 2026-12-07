from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from statistics import median, quantiles
from typing import Iterable, Mapping

from app.evidence_confidence_config import EVIDENCE_CONFIDENCE_CONFIG

CONFIDENCE_CONFIG = EVIDENCE_CONFIDENCE_CONFIG

_ACTIVITY_COLUMNS = (
    "compound_id",
    "protein_id",
    "assay_chembl_id",
    "assay_type",
    "standard_units",
    "pchembl_value",
    "document_year",
    "document_journal",
)
_OPTIONAL_ACTIVITY_COLUMNS = ("confidence_score",)


def _value(row: Mapping | sqlite3.Row, name: str):
    try:
        return row[name]
    except (KeyError, IndexError, TypeError):
        return None


def _row_keys(row) -> set[str]:
    if hasattr(row, "keys"):
        return set(row.keys())
    return set(row) if isinstance(row, Mapping) else set()


def _activity_table_columns(connection: sqlite3.Connection) -> set[str]:
    return {
        row[1] for row in connection.execute("PRAGMA table_info(activities)").fetchall()
    }


def _factor_maximum(factor: str) -> int:
    if factor == "measurements":
        return CONFIDENCE_CONFIG["measurement_points"]["five_or_more"]
    if factor == "agreement":
        return CONFIDENCE_CONFIG["agreement_points"]["up_to_0_5"]
    if factor == "sources":
        return CONFIDENCE_CONFIG["source_points"]["three_or_more"]
    if factor == "assay_type":
        return max(CONFIDENCE_CONFIG["assay_type_points"].values())
    if factor == "confidence_score":
        return CONFIDENCE_CONFIG["confidence_score_points"]["nine"]
    raise ValueError(f"Unknown Evidence Confidence factor: {factor}")


def _factor_available(factor: str, columns: set[str]) -> bool:
    required_columns = CONFIDENCE_CONFIG["factor_columns"][factor]
    return all(column in columns for column in required_columns)


def _interquartile_range(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    quartiles = quantiles(values, n=4, method="inclusive")
    return quartiles[2] - quartiles[0]


def calculate_evidence_confidence(
    activities: Iterable[Mapping | sqlite3.Row],
    available_fields: set[str] | None = None,
) -> dict:
    records = [
        row for row in activities
        if _value(row, "pchembl_value") is not None
    ]
    columns = set(available_fields) if available_fields is not None else (
        _row_keys(records[0]) if records else set()
    )

    independent = {}
    source_names = set()
    assay_types = set()
    confidence_scores = []
    duplicate_source_measurements = Counter()
    reasons = []
    flags = []
    missing_assay_ids = False
    missing_assay_types = False

    for index, row in enumerate(records):
        assay_id = _value(row, "assay_chembl_id")
        pchembl = float(_value(row, "pchembl_value"))
        journal = _value(row, "document_journal")
        journal_key = str(journal).strip().casefold() if journal else ""

        if assay_id:
            independent.setdefault((str(assay_id).strip().upper(), pchembl), pchembl)
        else:
            independent[("unknown-assay", index)] = pchembl
            missing_assay_ids = True

        if journal_key:
            source_names.add(journal_key)
            if assay_id:
                duplicate_source_measurements[
                    (str(assay_id).strip().upper(), pchembl, journal_key)
                ] += 1

        assay_type = _value(row, "assay_type")
        if assay_type is not None and str(assay_type).strip():
            assay_types.add(str(assay_type).strip().upper())
        else:
            missing_assay_types = True

        confidence_score = _value(row, "confidence_score")
        if confidence_score is not None:
            confidence_scores.append(int(confidence_score))

    values = list(independent.values())
    n_measurements = len(values)
    n_sources = len(source_names)
    assay_types_sorted = sorted(assay_types)
    measurement_max = _factor_maximum("measurements")
    agreement_max = _factor_maximum("agreement")
    source_max = _factor_maximum("sources")
    assay_max = _factor_maximum("assay_type")
    confidence_score_max = _factor_maximum("confidence_score")

    measurement_thresholds = CONFIDENCE_CONFIG["measurement_thresholds"]
    if n_measurements <= measurement_thresholds["one"]:
        measurement_points = CONFIDENCE_CONFIG["measurement_points"]["one"]
    elif n_measurements <= measurement_thresholds["two"]:
        measurement_points = CONFIDENCE_CONFIG["measurement_points"]["two"]
    elif n_measurements <= measurement_thresholds["three_to_four_max"]:
        measurement_points = CONFIDENCE_CONFIG["measurement_points"]["three_to_four"]
    else:
        measurement_points = CONFIDENCE_CONFIG["measurement_points"]["five_or_more"]
    reasons.append(
        f"القياسات المستقلة: {n_measurements} ({measurement_points}/{measurement_max} نقطة)."
    )
    if not records:
        reasons.insert(0, "لا توجد قياسات تحمل pChEMBL لهذا الزوج.")
    if missing_assay_ids:
        reasons.append(
            "معرّف الاختبار مفقود لبعض السجلات؛ عوملت هذه السجلات كقياسات منفصلة لتعذر إزالة التكرار."
        )

    pchembl_min = min(values) if values else None
    pchembl_max = max(values) if values else None
    pchembl_median = median(values) if values else None
    spread = pchembl_max - pchembl_min if values else None
    n_outliers = 0
    pchembl_iqr = _interquartile_range(values)
    if n_measurements >= 5:
        quartiles = quantiles(values, n=4, method="inclusive")
        initial_iqr = quartiles[2] - quartiles[0]
        outlier_margin = (
            initial_iqr * CONFIDENCE_CONFIG["agreement_outlier_iqr_multiplier"]
        )
        lower_fence = quartiles[0] - outlier_margin
        upper_fence = quartiles[2] + outlier_margin
        inlier_values = [
            value for value in values if lower_fence <= value <= upper_fence
        ]
        n_outliers = n_measurements - len(inlier_values)
        pchembl_iqr = _interquartile_range(inlier_values)
        if pchembl_iqr is None:
            raise ValueError("Cannot calculate pChEMBL IQR from fewer than two inliers.")
        if n_outliers:
            reasons.append(
                f"عدد القياسات الشاذة المستبعدة من حساب الاتفاق: {n_outliers} "
                "باستخدام حدود 1.5×IQR."
            )

    if n_measurements <= 1:
        agreement_points = 0
        reasons.append(
            f"لا يمكن تقييم اتفاق القيم بقياس مستقل واحد أو أقل (0/{agreement_max} نقطة)."
        )
    else:
        if n_measurements <= 4:
            agreement_metric = spread
            agreement_thresholds = CONFIDENCE_CONFIG["agreement_max_ranges"]
            metric_label = "مدى قيم pChEMBL"
            agreement_method = "range"
        else:
            agreement_metric = pchembl_iqr
            if agreement_metric is None:
                raise ValueError("Cannot calculate pChEMBL IQR for five or more measurements.")
            agreement_thresholds = CONFIDENCE_CONFIG["agreement_iqr_max_ranges"]
            metric_label = "IQR قيم pChEMBL"
            agreement_method = "iqr"

        if agreement_metric <= agreement_thresholds[0]:
            agreement_points = CONFIDENCE_CONFIG["agreement_points"]["up_to_0_5"]
            agreement_description = "اتفاق مرتفع"
        elif agreement_metric <= agreement_thresholds[1]:
            agreement_points = CONFIDENCE_CONFIG["agreement_points"]["up_to_1_0"]
            agreement_description = ""
        elif agreement_metric <= agreement_thresholds[2]:
            agreement_points = CONFIDENCE_CONFIG["agreement_points"]["up_to_1_5"]
            agreement_description = "الاتفاق محدود"
        else:
            agreement_points = CONFIDENCE_CONFIG["agreement_points"]["over_1_5"]
            agreement_description = "قيم pChEMBL متضاربة"

        if agreement_method == "range" and agreement_points == 0:
            reasons.append(
                f"مدى قيم pChEMBL متضارب من {pchembl_min:.3f} إلى {pchembl_max:.3f} "
                f"(المدى {agreement_metric:.3f}؛ 0/{agreement_max} نقطة)."
            )
        else:
            description = f"؛ {agreement_description}" if agreement_description else ""
            reasons.append(
                f"{metric_label} هو {agreement_metric:.3f}{description} "
                f"({agreement_points}/{agreement_max} نقطة)."
            )

    source_thresholds = CONFIDENCE_CONFIG["source_thresholds"]
    if n_sources <= source_thresholds["one"]:
        source_points = CONFIDENCE_CONFIG["source_points"]["one"]
    elif n_sources <= source_thresholds["two"]:
        source_points = CONFIDENCE_CONFIG["source_points"]["two"]
    else:
        source_points = CONFIDENCE_CONFIG["source_points"]["three_or_more"]
    if n_sources:
        reasons.append(
            f"تنوع المجلات المتاحة: {n_sources} ({source_points}/{source_max} نقطة). "
            "المجلة مؤشر تقريبي للمصدر؛ معرّف المستند غير متاح في بيانات المنصة."
        )
    else:
        reasons.append(
            "المصدر غير متاح في بيانات المنصة؛ استُبعد عامل المصادر من مقام الدرجة."
        )

    assay_type_points = CONFIDENCE_CONFIG["assay_type_points"]["other_or_unknown"]
    if "B" in assay_types_sorted:
        assay_type_points = CONFIDENCE_CONFIG["assay_type_points"]["B"]
        assay_reason = "نوع الاختبار يتضمن Binding (B)."
    elif "F" in assay_types_sorted:
        assay_type_points = CONFIDENCE_CONFIG["assay_type_points"]["F"]
        assay_reason = "نوع الاختبار يتضمن Functional (F)."
    elif assay_types_sorted:
        assay_reason = f"نوع الاختبار {', '.join(assay_types_sorted)} غير B/F."
    else:
        assay_reason = "نوع الاختبار غير متاح في سجلات هذا الزوج."
    if missing_assay_types and assay_types_sorted:
        assay_reason += " بعض أنواع الاختبارات غير متاحة."
    reasons.append(f"{assay_reason} ({assay_type_points}/{assay_max} نقطة).")

    confidence_score_points = 0
    confidence_column_available = _factor_available("confidence_score", columns)
    if not confidence_column_available:
        reasons.append(
            "confidence_score غير متاح في بيانات المنصة؛ استُبعد من مقام الدرجة."
        )
    elif confidence_scores:
        best_confidence = max(confidence_scores)
        if best_confidence == CONFIDENCE_CONFIG["confidence_score_thresholds"]["nine"]:
            confidence_score_points = CONFIDENCE_CONFIG["confidence_score_points"]["nine"]
        elif best_confidence in CONFIDENCE_CONFIG["confidence_score_thresholds"]["seven_to_eight"]:
            confidence_score_points = CONFIDENCE_CONFIG["confidence_score_points"]["seven_to_eight"]
        reasons.append(
            f"ChEMBL confidence_score المتاح: {best_confidence} "
            f"({confidence_score_points}/{confidence_score_max} نقطة)."
        )
    else:
        reasons.append("confidence_score غير متاح في سجلات هذا الزوج.")

    penalty_points = 0
    units = {
        str(_value(row, "standard_units")).strip().casefold()
        if _value(row, "standard_units") is not None
        else ""
        for row in records
    }
    if "standard_units" not in columns:
        reasons.append("وحدات القياس غير متاحة في بيانات المنصة؛ تعذر تقييمها.")
    elif any(unit and unit != "nm" for unit in units):
        penalty_points += CONFIDENCE_CONFIG["penalty_per_flag"]
        flags.append("non_nm_units")
        reasons.append("توجد وحدة قياس غير nM؛ خُصمت 5 نقاط.")
    if "" in units and "standard_units" in columns:
        reasons.append("وحدة القياس غير متاحة لبعض السجلات؛ لم تُخصم نقاط لعدم إمكان تقييمها.")

    if any(value < 3 or value > 12 for value in values):
        penalty_points += CONFIDENCE_CONFIG["penalty_per_flag"]
        flags.append("extreme_pchembl")
        reasons.append("توجد قيمة pChEMBL متطرفة (<3 أو >12)؛ خُصمت 5 نقاط.")

    years = [
        int(_value(row, "document_year"))
        for row in records
        if _value(row, "document_year") is not None
    ]
    if years and any(year < 1990 for year in years):
        penalty_points += CONFIDENCE_CONFIG["penalty_per_flag"]
        flags.append("pre_1990_source")
        reasons.append("يوجد مصدر أقدم من 1990؛ خُصمت 5 نقاط.")
    if "document_year" not in columns:
        reasons.append("سنة النشر غير متاحة في بيانات المنصة؛ تعذر تقييم حداثة المصدر.")
    elif len(years) < len(records):
        reasons.append("سنة النشر غير متاحة لبعض السجلات؛ تعذر تقييم حداثة المصدر.")

    if any(count > 1 for count in duplicate_source_measurements.values()):
        penalty_points += CONFIDENCE_CONFIG["penalty_per_flag"]
        flags.append("duplicate_source_measurements")
        reasons.append("توجد قياسات متطابقة في الاختبار والمجلة والقيمة؛ خُصمت 5 نقاط.")

    factor_points = {
        "measurements": measurement_points,
        "agreement": agreement_points,
        "sources": source_points,
        "assay_type": assay_type_points,
        "confidence_score": confidence_score_points,
    }
    factor_maxima = {}
    if _factor_available("measurements", columns):
        factor_maxima["measurements"] = _factor_maximum("measurements")
    if _factor_available("agreement", columns):
        factor_maxima["agreement"] = _factor_maximum("agreement")
    if _factor_available("sources", columns) and n_sources > 0:
        factor_maxima["sources"] = _factor_maximum("sources")
    if _factor_available("assay_type", columns):
        factor_maxima["assay_type"] = _factor_maximum("assay_type")
    if confidence_column_available:
        factor_maxima["confidence_score"] = _factor_maximum("confidence_score")

    if not _factor_available("sources", columns) or n_sources == 0:
        flags.append("source_unknown")

    available_maximum = sum(factor_maxima.values())
    earned_points = sum(factor_points[name] for name in factor_maxima)
    raw_score = max(
        0,
        min(
            CONFIDENCE_CONFIG["maximum_score"],
            sum(factor_points.values()) - penalty_points,
        ),
    )
    normalized_points = max(0, min(available_maximum, earned_points - penalty_points))
    score = int(
        normalized_points * CONFIDENCE_CONFIG["maximum_score"] / available_maximum + 0.5
    ) if available_maximum else 0

    single_measurement = n_measurements == 1
    if single_measurement:
        flags.append("single_measurement")
        if pchembl_median is not None and pchembl_median >= 7:
            reasons.append(
                f"القيمة عالية (pChEMBL {pchembl_median:g}) لكن الدليل قياس واحد فقط، "
                "فلا يمكن تأكيده مستقلًا."
            )
        else:
            reasons.append(
                "الدليل قياس واحد فقط، فلا يوجد تأكيد مستقل؛ هذا لا يعني ضعف المركّب."
            )

    if single_measurement and pchembl_median is not None and pchembl_median >= 10:
        flags.append("exceptional_single_value")
        reasons.append(
            "قيمة استثنائية بقياس واحد وغير مؤكَّدة؛ تحتاج مراجعة المصدر الأصلي "
            "(قد تكون خطأ وحدات أو إدخال)"
        )

    high_score = score >= CONFIDENCE_CONFIG["levels"]["high"]
    meets_high_requirements = (
        high_score and n_measurements >= 2 and n_sources >= 1
    )
    if meets_high_requirements:
        level = "high"
    elif score >= CONFIDENCE_CONFIG["levels"]["medium"]:
        level = "medium"
    else:
        level = "low"
    if high_score and not meets_high_requirements:
        if single_measurement:
            reasons.append("لا يُصنّف الزوج High قبل وجود قياسين مستقلين على الأقل.")
        if n_sources == 0:
            reasons.append("لا يُصنّف الزوج High دون مصدر معروف واحد على الأقل.")
    if level == "high" and agreement_points == 0 and n_measurements > 1:
        reasons.append(
            "رغم ضعف اتفاق قيم pChEMBL، تجاوزت الدرجة حد High بفضل نقاط القياسات والمصادر "
            "ونوع الاختبار؛ راجع مقياس الاتفاق قبل تفسير المستوى."
        )

    unavailable_factor_names = {
        "measurements": "القياسات",
        "agreement": "الاتفاق",
        "sources": "المصادر",
        "assay_type": "نوع الاختبار",
        "confidence_score": "confidence_score",
    }
    for factor in CONFIDENCE_CONFIG["factor_maxima"]:
        if factor not in factor_maxima and factor not in {"sources", "confidence_score"}:
            reasons.append(
                f"عامل {unavailable_factor_names[factor]} غير متاح في بيانات المنصة؛ "
                "استُبعد من مقام الدرجة."
            )

    raw_level = (
        "high" if raw_score >= CONFIDENCE_CONFIG["levels"]["high"]
        else "medium" if raw_score >= CONFIDENCE_CONFIG["levels"]["medium"]
        else "low"
    )
    return {
        "score": score,
        "level": level,
        "raw_score": raw_score,
        "raw_level": raw_level,
        "available_factor_maximum": available_maximum,
        "available_factors": list(factor_maxima),
        "single_measurement": single_measurement,
        "n_measurements": n_measurements,
        "n_sources": n_sources,
        "pchembl_min": pchembl_min,
        "pchembl_max": pchembl_max,
        "pchembl_median": pchembl_median,
        "pchembl_iqr": pchembl_iqr,
        "n_outliers": n_outliers,
        "assay_types": assay_types_sorted,
        "flags": flags,
        "reasons": reasons,
        "components": {
            **factor_points,
            "penalties": penalty_points,
            "factor_maxima": factor_maxima,
        },
    }


def calculate_bulk_evidence_confidence(
    connection: sqlite3.Connection,
    pairs: Iterable[tuple[int, int]],
) -> dict[tuple[int, int], dict]:
    unique_pairs = list(
        dict.fromkeys((int(compound_id), int(protein_id)) for compound_id, protein_id in pairs)
    )
    if not unique_pairs:
        return {}

    table_columns = _activity_table_columns(connection)
    selected_columns = [
        column for column in _ACTIVITY_COLUMNS + _OPTIONAL_ACTIVITY_COLUMNS
        if column in table_columns
    ]
    grouped = defaultdict(list)
    chunk_size = 200
    columns = ", ".join(selected_columns)
    for start in range(0, len(unique_pairs), chunk_size):
        chunk = unique_pairs[start:start + chunk_size]
        pair_clause = " OR ".join("(compound_id = ? AND protein_id = ?)" for _ in chunk)
        parameters = [value for pair in chunk for value in pair]
        rows = connection.execute(
            f"SELECT {columns} FROM activities "
            f"WHERE pchembl_value IS NOT NULL AND ({pair_clause})",
            parameters,
        ).fetchall()
        for row in rows:
            grouped[(int(row["compound_id"]), int(row["protein_id"]))].append(row)

    return {
        pair: calculate_evidence_confidence(
            grouped.get(pair, []), available_fields=table_columns
        )
        for pair in unique_pairs
    }


def calculate_confidence_distribution(connection: sqlite3.Connection) -> dict:
    table_columns = _activity_table_columns(connection)
    selected_columns = [
        column for column in _ACTIVITY_COLUMNS + _OPTIONAL_ACTIVITY_COLUMNS
        if column in table_columns
    ]
    rows = connection.execute(
        f"SELECT {', '.join(selected_columns)} "
        "FROM activities WHERE pchembl_value IS NOT NULL"
    ).fetchall()
    grouped = defaultdict(list)
    for row in rows:
        grouped[(int(row["compound_id"]), int(row["protein_id"]))].append(row)

    distribution = {
        "high": 0,
        "medium": 0,
        "low": 0,
        "single_measurement_pairs": 0,
        "source_unknown_pairs": 0,
    }
    for activities in grouped.values():
        result = calculate_evidence_confidence(activities, available_fields=table_columns)
        distribution[result["level"]] += 1
        distribution["single_measurement_pairs"] += int(result["single_measurement"])
        distribution["source_unknown_pairs"] += int("source_unknown" in result["flags"])

    total_pairs = len(grouped)
    distribution["total_pairs"] = total_pairs
    distribution["single_measurement_percentage"] = round(
        distribution["single_measurement_pairs"] * 100 / total_pairs, 2
    ) if total_pairs else 0.0
    distribution["source_unknown_percentage"] = round(
        distribution["source_unknown_pairs"] * 100 / total_pairs, 2
    ) if total_pairs else 0.0
    return distribution
