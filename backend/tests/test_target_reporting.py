import sqlite3
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import main
from app.config import Settings


class TargetReportingApiTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE proteins (
              id INTEGER PRIMARY KEY, chembl_id TEXT, name TEXT, organism TEXT,
              target_type TEXT, uniprot_id TEXT, pdb_id TEXT, fasta TEXT
            );
            CREATE TABLE compounds (
              id INTEGER PRIMARY KEY, chembl_id TEXT, name TEXT, smiles TEXT
            );
            CREATE TABLE activities (
              id INTEGER PRIMARY KEY, compound_id INTEGER, protein_id INTEGER,
              assay_chembl_id TEXT, assay_description TEXT, assay_type TEXT,
              standard_type TEXT, standard_value REAL, standard_units TEXT,
              pchembl_value REAL, document_year INTEGER, document_journal TEXT
            );
            INSERT INTO proteins VALUES
              (1, 'CHEMBL_REPORT', 'Report target', 'Homo sapiens', 'SINGLE PROTEIN', NULL, NULL, NULL),
              (2, 'CHEMBL203', 'Epidermal growth factor receptor', 'Homo sapiens', 'SINGLE PROTEIN', NULL, NULL, NULL);
            INSERT INTO compounds VALUES
              (1, 'CHEMBL_ONE', 'One', 'C'),
              (2, 'CHEMBL_TWO', 'Two', 'CC'),
              (3, 'CHEMBL_THREE', 'Three', 'CCC'),
              (4, 'CHEMBL_EXCEPTIONAL', 'Exceptional', 'CCCC'),
              (5, 'CHEMBL_NO_PCHEMBL', 'No pChEMBL', 'CCCCC');
            INSERT INTO activities VALUES
              (1, 1, 1, 'A1', 'assay description', 'B', 'IC50', 10, 'nM', 9.0, 2020, 'Journal A'),
              (2, 2, 1, 'A2', 'assay description', 'B', 'IC50', 20, 'nM', 8.0, 2020, 'Journal A'),
              (3, 2, 1, 'A3', 'assay description', 'B', 'IC50', 15, 'nM', 8.2, 2021, 'Journal B'),
              (4, 3, 1, 'A4', 'assay description', 'F', 'EC50', 30, 'nM', 7.0, 2022, NULL),
              (5, 1, 2, 'A5', 'EGFR assay description', 'B', 'IC50', 25, 'nM', 7.5, 2021, 'Journal A'),
              (6, 4, 1, 'A6', 'assay description', 'B', 'IC50', 5, 'nM', 10.5, 2022, 'Journal C'),
              (7, 5, 1, 'A7', 'assay description', 'B', 'IC50', 10, 'nM', NULL, 2023, NULL);
            """
        )
        self.database_patch = patch("app.main.db", return_value=self.connection)
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.addCleanup(self.connection.close)

    def test_report_supports_missing_pdb_few_compounds_and_both_languages(self):
        english = main.target_report("CHEMBL_REPORT")
        arabic = main.target_report("CHEMBL_REPORT", lang="ar")

        self.assertIsNone(english["target"]["pdb_id"])
        self.assertEqual(english["target"]["compound_count"], 5)
        self.assertEqual(english["target"]["pchembl_compound_count"], 4)
        self.assertEqual(english["target"]["activity_count"], 6)
        self.assertEqual(english["target"]["pchembl_activity_count"], 5)
        self.assertEqual(english["quality"]["total_scored_pairs"], 4)
        self.assertEqual(len(english["top_compounds"]), 4)
        self.assertEqual(english["language"], "en")
        self.assertEqual(arabic["language"], "ar")
        self.assertIn("تقيس درجة الثقة", arabic["limitations"][0])
        self.assertIn("بقية السجلات لا تُقيَّم", arabic["pchembl_scope_note"])
        self.assertIn(
            "يجمع هدف EGFR",
            main.target_report("CHEMBL203", lang="ar")["mutation_context_note"],
        )
        self.assertEqual(
            english["top_compounds"][0]["compound_chembl_id"],
            "CHEMBL_EXCEPTIONAL",
        )
        exceptional = next(
            item for item in english["top_compounds"]
            if item["compound_chembl_id"] == "CHEMBL_EXCEPTIONAL"
        )
        self.assertTrue(exceptional["exceptional_single_value"])
        self.assertEqual(
            [item["compound_chembl_id"] for item in english["data_gaps"]["exceptional_single_values"]],
            ["CHEMBL_EXCEPTIONAL"],
        )

    def test_report_keeps_pchembl_order_and_scores_identical_to_existing_api(self):
        report = main.target_report("CHEMBL_REPORT", lang="en")
        existing = main.top_ligands("CHEMBL_REPORT", limit=15)

        self.assertEqual(
            [item["compound_chembl_id"] for item in report["top_compounds"]],
            [item["chembl_id"] for item in existing],
        )
        self.assertEqual(
            [item["pchembl_value"] for item in report["top_compounds"]],
            [item["pchembl_value"] for item in existing],
        )
        self.assertEqual(
            [item["score"] for item in report["top_compounds"]],
            [item["evidence_confidence"]["score"] for item in existing],
        )

    def test_report_handles_missing_optional_activity_fields_and_pchembl(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE proteins (id INTEGER PRIMARY KEY, chembl_id TEXT);
            CREATE TABLE compounds (id INTEGER PRIMARY KEY);
            CREATE TABLE activities (
              id INTEGER PRIMARY KEY, compound_id INTEGER, protein_id INTEGER
            );
            INSERT INTO proteins VALUES (1, 'CHEMBL_SPARSE');
            INSERT INTO compounds VALUES (1);
            INSERT INTO activities VALUES (1, 1, 1);
            """
        )
        with patch("app.main.db", return_value=connection):
            report = main.target_report("CHEMBL_SPARSE", lang="en")

        self.assertEqual(report["target"]["activity_count"], 1)
        self.assertEqual(report["target"]["compound_count"], 1)
        self.assertEqual(report["target"]["pchembl_activity_count"], 0)
        self.assertEqual(report["target"]["pchembl_compound_count"], 0)
        self.assertEqual(report["top_compounds"], [])
        self.assertEqual(report["quality"]["total_scored_pairs"], 0)
        self.assertIsNone(report["mutation_context_note"])
        connection.close()

    def test_report_uses_recorded_chembl_metadata_and_explicit_missing_label(self):
        with patch.object(main.settings, "chembl_version", ""), patch.object(
            main.settings, "chembl_download_date", ""
        ):
            unrecorded = main.target_report("CHEMBL_REPORT")
        self.assertIsNone(unrecorded["provenance"]["chembl_version"])
        self.assertIsNone(unrecorded["provenance"]["chembl_download_date"])

        with patch.object(main.settings, "chembl_version", "CHEMBL test version"), patch.object(
            main.settings, "chembl_download_date", "2025-02-01"
        ):
            recorded = main.target_report("CHEMBL_REPORT")
        self.assertEqual(recorded["provenance"]["chembl_version"], "CHEMBL test version")
        self.assertEqual(recorded["provenance"]["chembl_download_date"], "2025-02-01")

    def test_report_target_counts_match_database_aggregates(self):
        report = main.target_report("CHEMBL203")
        with main.db() as connection:
            protein_id = connection.execute(
                "SELECT id FROM proteins WHERE UPPER(chembl_id) = 'CHEMBL203'"
            ).fetchone()[0]
            counts = connection.execute(
                """
                SELECT COUNT(DISTINCT compound_id), COUNT(*),
                       COUNT(DISTINCT CASE WHEN pchembl_value IS NOT NULL THEN compound_id END),
                       SUM(CASE WHEN pchembl_value IS NOT NULL THEN 1 ELSE 0 END)
                FROM activities WHERE protein_id = ?
                """,
                (protein_id,),
            ).fetchone()

        self.assertEqual(report["target"]["compound_count"], counts[0])
        self.assertEqual(report["target"]["activity_count"], counts[1])
        self.assertEqual(report["target"]["pchembl_compound_count"], counts[2])
        self.assertEqual(report["target"]["pchembl_activity_count"], counts[3])

    def test_tox21_is_enabled_by_default_and_can_be_disabled(self):
        self.assertTrue(Settings(_env_file=None).ENABLE_TOX21)
        with patch.object(main.settings, "ENABLE_TOX21", False):
            self.assertEqual(
                main.feature_flags(),
                {"ENABLE_TOX21": False, "TOX21_AVAILABLE": False},
            )
            admet_status = main.model_status()["admet"]
            self.assertFalse(admet_status["enabled"])
            self.assertFalse(admet_status["available"])
            self.assertIsNone(admet_status["type"])
            self.assertIsNone(admet_status["metrics"])
            self.assertIsNone(admet_status["scope"])
            with self.assertRaises(HTTPException) as raised:
                main.admet(main.AdmetRequest(smiles="CC"))
        self.assertEqual(raised.exception.status_code, 404)
        self.assertEqual(raised.exception.detail["error"], "feature_disabled")

    def test_tox21_rejects_invalid_smiles(self):
        with patch.object(main.settings, "ENABLE_TOX21", True):
            with self.assertRaises(HTTPException) as raised:
                main.admet(main.AdmetRequest(smiles="not-a-smiles"))

        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(raised.exception.detail["error"], "validation_error")

    def test_tox21_enabled_runtime_returns_assay_predictions(self):
        expected = {
            "available": True,
            "predictions": [{"assay": "NR-AR", "assay_activity_score": 0.2}],
        }
        with patch.object(main.settings, "ENABLE_TOX21", True), patch(
            "app.main.tox21_runtime_available", return_value=True
        ), patch("app.services.admet.predict", return_value=expected):
            result = main.admet(main.AdmetRequest(smiles="CC"))

        self.assertEqual(result, expected)

    def test_tox21_serves_every_trained_assay_with_real_weights(self):
        """The shipped bundle must score each assay it reports a metric for."""
        from app.services import admet as admet_service

        if not admet_service.available():
            self.skipTest("No trained Tox21 bundle is present.")
        with patch.object(main.settings, "ENABLE_TOX21", True):
            result = main.admet(main.AdmetRequest(smiles="CC(=O)Oc1ccccc1C(=O)O"))

        self.assertTrue(result["available"])
        reported = {
            task
            for task, metrics in (result["metrics"] or {}).get("tasks", {}).items()
            if metrics.get("roc_auc") is not None
        }
        scored = {row["assay"] for row in result["predictions"]}
        self.assertTrue(reported)
        self.assertTrue(reported.issubset(scored))
        for row in result["predictions"]:
            self.assertGreaterEqual(row["assay_activity_score"], 0.0)
            self.assertLessEqual(row["assay_activity_score"], 1.0)

    def test_activity_classifier_beats_chance_before_it_is_served(self):
        """The classifier endpoint must refuse to serve a model at or below chance."""
        from app.services import dti_classifier

        if not dti_classifier.available():
            self.skipTest("No trained activity classifier is present.")
        self.assertGreater(dti_classifier.gate_roc_auc(), 0.5)

        status = main.activity_classifier_status()
        self.assertTrue(status["available"])
        self.assertIsNotNone(status["type"])

        with patch("app.services.dti_classifier.available", return_value=False):
            with self.assertRaises(HTTPException) as raised:
                main.activity_classify(
                    main.ActivityClassifyRequest(
                        target_sequence="M" * 40, smiles=["CC(=O)Oc1ccccc1C(=O)O"]
                    )
                )
        self.assertEqual(raised.exception.status_code, 503)

    def test_model_status_metrics_belong_to_the_served_model(self):
        """`metrics` must not carry a retired model's numbers."""
        status = main.model_status()
        retired = status["retired_models"]
        self.assertLess(retired["dual_gru_roc_auc"], 0.5)
        self.assertLess(retired["hashed_ngram_logistic_regression_roc_auc"], 0.5)
        if status["metrics"] is not None:
            self.assertEqual(status["metrics"], status["served_model_metrics"])

    def test_every_served_split_metric_says_what_it_measures(self):
        """No split may publish a number without saying which model produced it."""
        status = main.model_status()
        served = status["served_model_metrics"]
        if served is None:
            self.skipTest("No served model metrics manifest is present.")
        splits = served["test_metrics"]
        self.assertIn("random", splits)
        for name, entry in splits.items():
            with self.subTest(split=name):
                self.assertIn("measures", entry)
                self.assertTrue(str(entry["measures"]).strip())
                self.assertIn("fitted_rows", entry)
                self.assertIn("test_rows", entry)
        self.assertEqual(splits["random"]["measures"], "the served artifact")
        for name in ("cold_protein", "cold_drug"):
            self.assertTrue(splits[name]["measures"].startswith("a fresh forest"))
        self.assertEqual(
            status["cold_protein_ci_measures"], splits["cold_protein"]["measures"]
        )

    def test_unknown_target_returns_not_found(self):
        with self.assertRaises(HTTPException) as raised:
            main.target_report("CHEMBL_MISSING", lang="en")

        self.assertEqual(raised.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
