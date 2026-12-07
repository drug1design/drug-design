import sqlite3
import unittest

from app.services.evidence_confidence import (
    calculate_bulk_evidence_confidence,
    calculate_confidence_distribution,
    calculate_evidence_confidence,
)


def activity(
    pchembl_value,
    assay_chembl_id="ASSAY1",
    assay_type="B",
    standard_units="nM",
    document_year=2020,
    document_journal="Journal 1",
):
    return {
        "pchembl_value": pchembl_value,
        "assay_chembl_id": assay_chembl_id,
        "assay_type": assay_type,
        "standard_units": standard_units,
        "document_year": document_year,
        "document_journal": document_journal,
    }


class EvidenceConfidenceTests(unittest.TestCase):
    def test_single_measurement_cannot_be_high(self):
        result = calculate_evidence_confidence([activity(8.0)])

        self.assertIn(result["level"], {"low", "medium"})
        self.assertEqual(result["n_measurements"], 1)
        self.assertTrue(result["single_measurement"])
        self.assertIn("single_measurement", result["flags"])

    def test_exceptional_single_value_flag_is_informational(self):
        ordinary = calculate_evidence_confidence([activity(9.0)])
        exceptional = calculate_evidence_confidence([activity(10.0)])
        multiple = calculate_evidence_confidence([
            activity(10.0, assay_chembl_id="ASSAY1"),
            activity(10.1, assay_chembl_id="ASSAY2"),
        ])

        self.assertNotIn("exceptional_single_value", ordinary["flags"])
        self.assertIn("exceptional_single_value", exceptional["flags"])
        self.assertNotIn("exceptional_single_value", multiple["flags"])
        self.assertEqual(exceptional["score"], ordinary["score"])
        self.assertTrue(any(
            "قيمة استثنائية بقياس واحد وغير مؤكَّدة؛ تحتاج مراجعة المصدر الأصلي "
            "(قد تكون خطأ وحدات أو إدخال)" in reason
            for reason in exceptional["reasons"]
        ))

    def test_nine_measurements_four_sources_and_binding_are_high(self):
        records = [
            activity(
                7.8 + (index % 4) * 0.1,
                assay_chembl_id=f"ASSAY{index}",
                document_journal=f"Journal {index % 4}",
            )
            for index in range(9)
        ]

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["score"], 100)
        self.assertEqual(result["raw_score"], 90)
        self.assertEqual(result["level"], "high")
        self.assertEqual(result["n_measurements"], 9)
        self.assertEqual(result["n_sources"], 4)

    def test_conflicting_measurements_lose_agreement_points(self):
        records = [
            activity(value, assay_chembl_id=f"ASSAY{index}")
            for index, value in enumerate((5.0, 6.0, 7.0, 8.5))
        ]

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["components"]["agreement"], 0)
        self.assertTrue(any("متضارب من 5.000 إلى 8.500" in reason for reason in result["reasons"]))

    def test_high_level_discloses_conflicting_values_without_changing_thresholds(self):
        records = [
            activity(
                value,
                assay_chembl_id=f"ASSAY{index}",
                document_journal=f"Journal {index % 3}",
            )
            for index, value in enumerate((5.0, 5.1, 5.2, 5.3, 5.4, 7.0))
        ]

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["score"], 100)
        self.assertEqual(result["level"], "high")
        self.assertEqual(result["n_outliers"], 1)
        self.assertTrue(any("IQR قيم pChEMBL" in reason for reason in result["reasons"]))

    def test_many_measurements_keep_high_agreement_despite_extreme_outliers(self):
        records = [
            activity(
                (7.8, 7.9, 8.0, 8.1, 8.2)[index % 5],
                assay_chembl_id=f"ASSAY{index}",
            )
            for index in range(195)
        ]
        records.extend(
            activity(value, assay_chembl_id=f"OUTLIER{index}")
            for index, value in enumerate((2.0, 3.0, 13.0, 14.0, 15.0))
        )

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["n_measurements"], 200)
        self.assertEqual(result["components"]["agreement"], 25)
        self.assertEqual(result["n_outliers"], 5)
        self.assertLessEqual(result["pchembl_iqr"], 0.5)
        self.assertTrue(any("القياسات الشاذة المستبعدة من حساب الاتفاق: 5" in reason for reason in result["reasons"]))

    def test_six_genuinely_conflicting_measurements_get_zero_agreement(self):
        values = (5.0, 5.7, 6.4, 7.1, 7.8, 8.5)
        result = calculate_evidence_confidence([
            activity(value, assay_chembl_id=f"ASSAY{index}")
            for index, value in enumerate(values)
        ])

        self.assertEqual(result["components"]["agreement"], 0)
        self.assertEqual(result["n_outliers"], 0)
        self.assertGreater(result["pchembl_iqr"], 1.5)

    def test_up_to_four_measurements_retain_previous_range_scoring(self):
        cases = (
            ((7.0, 7.4), 25, 56),
            ((7.0, 7.4, 7.8), 18, 59),
            ((5.0, 6.0, 7.0, 8.5), 0, 39),
        )
        for values, expected_agreement, expected_score in cases:
            with self.subTest(measurement_count=len(values)):
                result = calculate_evidence_confidence([
                    activity(value, assay_chembl_id=f"ASSAY{index}")
                    for index, value in enumerate(values)
                ])

                self.assertEqual(
                    result["components"]["agreement"], expected_agreement
                )
                self.assertEqual(result["score"], expected_score)
                self.assertEqual(result["n_outliers"], 0)

    def test_missing_assay_and_confidence_fields_are_reported(self):
        result = calculate_evidence_confidence([
            activity(8.0, assay_type=None, document_journal=None)
        ])

        self.assertEqual(result["level"], "low")
        self.assertEqual(result["components"]["assay_type"], 3)
        self.assertEqual(result["components"]["confidence_score"], 0)
        self.assertTrue(any("confidence_score غير متاح في بيانات المنصة" in reason for reason in result["reasons"]))
        self.assertTrue(any("المصدر غير متاح في بيانات المنصة" in reason for reason in result["reasons"]))

    def test_missing_units_are_reported_without_inventing_a_penalty(self):
        result = calculate_evidence_confidence([
            activity(8.0, standard_units=None)
        ])

        self.assertEqual(result["components"]["penalties"], 0)
        self.assertNotIn("non_nm_units", result["flags"])
        self.assertTrue(any("وحدة القياس غير متاحة" in reason for reason in result["reasons"]))

    def test_non_nm_extreme_and_old_source_add_flags_and_penalties(self):
        result = calculate_evidence_confidence([
            activity(12.5, standard_units="uM", document_year=1980)
        ])

        self.assertEqual(
            set(result["flags"]),
            {
                "non_nm_units", "extreme_pchembl", "pre_1990_source",
                "single_measurement", "exceptional_single_value",
            },
        )
        self.assertEqual(result["components"]["penalties"], 15)
        self.assertTrue(result["single_measurement"])

    def test_unavailable_confidence_score_does_not_dilute_normalized_score(self):
        records = [
            activity(8.0, assay_chembl_id="ASSAY1"),
            activity(8.2, assay_chembl_id="ASSAY2"),
        ]

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["available_factor_maximum"], 90)
        self.assertEqual(result["score"], 56)
        self.assertNotIn("confidence_score", result["available_factors"])
        self.assertTrue(any("confidence_score غير متاح في بيانات المنصة" in reason for reason in result["reasons"]))

    def test_source_unknown_is_excluded_but_cannot_meet_high_gate(self):
        records = [
            activity(8.0, assay_chembl_id="ASSAY1", document_journal=None),
            activity(8.1, assay_chembl_id="ASSAY2", document_journal=None),
        ]

        result = calculate_evidence_confidence(records)

        self.assertEqual(result["available_factor_maximum"], 70)
        self.assertEqual(result["score"], 71)
        self.assertEqual(result["level"], "medium")
        self.assertIn("source_unknown", result["flags"])
        self.assertFalse(result["single_measurement"])

    def test_available_but_missing_confidence_score_rows_remains_in_denominator(self):
        records = [
            activity(8.0, assay_chembl_id="ASSAY1"),
            activity(8.2, assay_chembl_id="ASSAY2"),
        ]

        result = calculate_evidence_confidence(
            records,
            available_fields={
                "assay_chembl_id",
                "assay_type",
                "standard_units",
                "pchembl_value",
                "document_year",
                "document_journal",
                "confidence_score",
            },
        )

        self.assertEqual(result["available_factor_maximum"], 100)
        self.assertEqual(result["score"], 50)
        self.assertIn("confidence_score", result["available_factors"])
        self.assertTrue(any("confidence_score غير متاح في سجلات هذا الزوج" in reason for reason in result["reasons"]))

    def test_duplicate_assay_value_is_counted_once_and_flagged(self):
        result = calculate_evidence_confidence([
            activity(8.0),
            activity(8.0),
            activity(8.1, assay_chembl_id="ASSAY2", document_journal="Journal 2"),
        ])

        self.assertEqual(result["n_measurements"], 2)
        self.assertIn("duplicate_source_measurements", result["flags"])

    def test_bulk_loader_returns_scores_for_requested_pairs(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE activities (
              compound_id INTEGER, protein_id INTEGER, assay_chembl_id TEXT,
              assay_type TEXT, standard_units TEXT, pchembl_value REAL,
              document_year INTEGER, document_journal TEXT
            )
            """
        )
        connection.executemany(
            "INSERT INTO activities VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, 2, "A1", "B", "nM", 8.0, 2020, "Journal 1"),
                (1, 2, "A2", "B", "nM", 8.2, 2021, "Journal 2"),
                (3, 2, "A3", "F", "nM", 7.0, 2021, "Journal 3"),
            ],
        )

        result = calculate_bulk_evidence_confidence(connection, [(1, 2), (3, 2)])

        self.assertEqual(result[(1, 2)]["n_measurements"], 2)
        self.assertEqual(result[(3, 2)]["level"], "low")
        distribution = calculate_confidence_distribution(connection)
        self.assertEqual(distribution["total_pairs"], 2)
        self.assertEqual(distribution["single_measurement_pairs"], 1)
        self.assertEqual(distribution["single_measurement_percentage"], 50.0)
        connection.close()


if __name__ == "__main__":
    unittest.main()
