"""Tests for model-driven ranking on /api/predict.

The platform's recorded-measurement ranking stays the default. These tests
cover the "predicted" mode, which scores stored candidates with the served
DTI regressor, and the fallbacks that keep the response honest when the model
cannot be applied.
"""

import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from app import main

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DAVIS_BUNDLES = (
    BACKEND_ROOT / "models" / "baseline" / "davis_served.joblib",
    BACKEND_ROOT / "models" / "baseline" / "davis_random_forest.joblib",
)


def _baseline_payload(predictions):
    """Build a dti_baseline.predict-shaped payload for the given SMILES scores."""
    return {
        "dataset": "davis",
        "affinity_scale": "pKd (calculated from nM)",
        "feature_spec": {},
        "results": [
            {
                "input": smiles,
                "valid": True,
                "prediction": prediction,
                "affinity_scale": "pKd (calculated from nM)",
                "confidence": "high" if prediction is not None else "low",
                "applicability_domain": {
                    "status": "inside" if prediction is not None else "outside"
                },
                "uncertainty": (
                    {"lower": prediction - 0.5, "upper": prediction + 0.5}
                    if prediction is not None
                    else {"status": "not estimated"}
                ),
            }
            for smiles, prediction in predictions.items()
        ],
    }


class PredictedRankingTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE proteins (
              id INTEGER PRIMARY KEY, chembl_id TEXT, name TEXT, pdb_id TEXT,
              fasta TEXT
            );
            CREATE TABLE compounds (
              id INTEGER PRIMARY KEY, chembl_id TEXT, name TEXT, smiles TEXT,
              molecular_weight REAL, alogp REAL, max_phase TEXT,
              ro5_violations INTEGER
            );
            CREATE TABLE activities (
              id INTEGER PRIMARY KEY, compound_id INTEGER, protein_id INTEGER,
              assay_chembl_id TEXT, assay_description TEXT, assay_type TEXT,
              standard_type TEXT, standard_relation TEXT, standard_value REAL,
              standard_units TEXT, pchembl_value REAL, document_year INTEGER,
              document_journal TEXT
            );
            INSERT INTO proteins VALUES
              (1, 'CHEMBL_TARGET', 'EGFR kinase', '1M17', 'MKTAYIAKQRQISFVKSHFSRQDILDLWIYHTQGYFPQ');
            INSERT INTO compounds VALUES
              (1, 'CHEMBL_STRONG_RECORD', 'Strong record', 'CCO', NULL, NULL, NULL, NULL),
              (2, 'CHEMBL_MIDDLE_RECORD', 'Middle record', 'CCCO', NULL, NULL, NULL, NULL),
              (3, 'CHEMBL_WEAK_RECORD', 'Weak record', 'c1ccccc1', NULL, NULL, NULL, NULL);
            INSERT INTO activities VALUES
              (1, 1, 1, 'ASSAY_1', 'Binding', 'B', 'IC50', '=', 10, 'nM', 9.5, 2022, 'Journal A'),
              (2, 2, 1, 'ASSAY_2', 'Binding', 'B', 'IC50', '=', 20, 'nM', 8.5, 2021, 'Journal B'),
              (3, 3, 1, 'ASSAY_3', 'Binding', 'B', 'Ki', '=', 30, 'nM', 7.5, 2020, 'Journal C');
            """
        )
        self.database_patch = patch("app.main.db", return_value=self.connection)
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.addCleanup(self.connection.close)

    def _predict(self, **kwargs):
        return main.predict(
            main.PredictRequest(input_type="pdb", value="1M17", **kwargs)
        )

    def test_default_ranking_still_uses_recorded_measurements(self):
        with patch("app.main.model_status", return_value={"available": True}):
            response = self._predict()

        self.assertEqual(response["ranking"]["applied"], "experimental")
        self.assertEqual(response["ranking"]["candidates_scored"], 0)
        self.assertEqual(
            [result["chembl_id"] for result in response["results"]],
            ["CHEMBL_STRONG_RECORD", "CHEMBL_MIDDLE_RECORD", "CHEMBL_WEAK_RECORD"],
        )
        for result in response["results"]:
            self.assertIsNone(result["model_affinity"])
            self.assertEqual(result["prediction_source"], "ChEMBL pChEMBL ranking")

    def test_predicted_ranking_reorders_by_model_output(self):
        # The model disagrees with the recorded order: the weakest measurement
        # gets the highest predicted affinity.
        payload = _baseline_payload({"CCO": 6.0, "CCCO": 7.0, "c1ccccc1": 8.0})
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict", return_value=payload
        ):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["applied"], "predicted")
        self.assertIsNone(response["ranking"]["reason"])
        self.assertEqual(response["ranking"]["candidates_scored"], 3)
        self.assertEqual(
            [result["chembl_id"] for result in response["results"]],
            ["CHEMBL_WEAK_RECORD", "CHEMBL_MIDDLE_RECORD", "CHEMBL_STRONG_RECORD"],
        )
        top = response["results"][0]
        self.assertEqual(top["model_affinity"], 8.0)
        self.assertEqual(top["model_affinity_scale"], "pKd (calculated from nM)")
        self.assertEqual(top["model_confidence"], "high")
        self.assertIn("RandomForest predicted", top["prediction_source"])
        # The recorded measurement is still reported alongside the prediction.
        self.assertEqual(top["predicted_affinity"], 7.5)
        self.assertEqual(top["evidence_label"], "Experimental")

    def test_unscored_candidates_rank_below_scored_ones(self):
        payload = _baseline_payload({"CCO": None, "CCCO": None, "c1ccccc1": 5.0})
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict", return_value=payload
        ):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["applied"], "predicted")
        self.assertEqual(response["ranking"]["candidates_scored"], 1)
        self.assertEqual(response["results"][0]["chembl_id"], "CHEMBL_WEAK_RECORD")
        # Out-of-domain candidates keep their recorded order underneath.
        self.assertEqual(
            [result["chembl_id"] for result in response["results"][1:]],
            ["CHEMBL_STRONG_RECORD", "CHEMBL_MIDDLE_RECORD"],
        )
        self.assertEqual(
            response["results"][1]["prediction_source"], "ChEMBL pChEMBL ranking"
        )

    def test_unavailable_model_falls_back_and_says_why(self):
        with patch(
            "app.main.model_status",
            return_value={"available": False, "reason": "gate not passed"},
        ):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["requested"], "predicted")
        self.assertEqual(response["ranking"]["applied"], "experimental")
        self.assertIn("cold-protein gate", response["ranking"]["reason"])
        self.assertEqual(
            [result["chembl_id"] for result in response["results"]],
            ["CHEMBL_STRONG_RECORD", "CHEMBL_MIDDLE_RECORD", "CHEMBL_WEAK_RECORD"],
        )

    def test_empty_applicability_domain_falls_back_and_says_why(self):
        payload = _baseline_payload({"CCO": None, "CCCO": None, "c1ccccc1": None})
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict", return_value=payload
        ):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["applied"], "experimental")
        self.assertIn("applicability domain", response["ranking"]["reason"])
        self.assertEqual(
            [result["chembl_id"] for result in response["results"]],
            ["CHEMBL_STRONG_RECORD", "CHEMBL_MIDDLE_RECORD", "CHEMBL_WEAK_RECORD"],
        )

    def test_missing_target_sequence_falls_back_and_says_why(self):
        self.connection.execute("UPDATE proteins SET fasta = NULL WHERE id = 1")
        with patch("app.main.model_status", return_value={"available": True}):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["applied"], "experimental")
        self.assertIn("no stored sequence", response["ranking"]["reason"])

    def test_model_failure_falls_back_instead_of_erroring(self):
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict",
            side_effect=FileNotFoundError("no trained baseline"),
        ):
            response = self._predict(ranking="predicted")

        self.assertEqual(response["ranking"]["applied"], "experimental")
        self.assertIn("no trained baseline", response["ranking"]["reason"])

    def test_candidate_pool_scores_more_candidates_than_are_returned(self):
        payload = _baseline_payload({"CCO": 6.0, "CCCO": 7.0, "c1ccccc1": 8.0})
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict", return_value=payload
        ):
            response = self._predict(ranking="predicted", top_n=1, candidate_pool=3)

        self.assertEqual(response["ranking"]["candidates_considered"], 3)
        self.assertEqual(len(response["results"]), 1)
        # Top-1 by prediction, not the top-1 by recorded measurement.
        self.assertEqual(response["results"][0]["chembl_id"], "CHEMBL_WEAK_RECORD")

    def test_candidate_pool_bounds_the_scored_set(self):
        payload = _baseline_payload({"CCO": 6.0})
        with patch("app.main.model_status", return_value={"available": True}), patch(
            "app.services.dti_baseline.predict", return_value=payload
        ) as baseline:
            self._predict(ranking="predicted", top_n=1, candidate_pool=1)

        self.assertEqual(baseline.call_args.args[2], ["CCO"])


class BatchedScoringEquivalenceTests(unittest.TestCase):
    """The batched tree pass must return what a per-row pass returns."""

    def test_batched_predictions_match_per_row_scoring(self):
        if not any(path.is_file() for path in DAVIS_BUNDLES):
            self.skipTest("No trained Davis baseline is available in this checkout.")
        import numpy as np

        from app.services import dti_baseline

        sequence = "MKTAYIAKQRQISFVKSHFSRQDILDLWIYHTQGYFPQMMSFKGLWKNNAVLDSMKIGCLE"
        smiles = ["CCO", "c1ccccc1", "CC(=O)Oc1ccccc1C(=O)O"]
        batched = dti_baseline.predict("davis", sequence, smiles)

        bundle = dti_baseline.load_bundle("davis")
        protein = (
            dti_baseline._protein_kmer_encoding(sequence)
            if bundle.get("protein_encoder") == "hashed_3mer_crc32_l2"
            else dti_baseline._protein_encoding(sequence)
        )
        for row in batched["results"]:
            if row.get("prediction") is None:
                continue
            fingerprint = dti_baseline._fingerprint(row["input"])
            features = np.concatenate((fingerprint.astype(np.float32), protein))[None, :]
            per_row = np.fromiter(
                (float(tree.predict(features)[0]) for tree in bundle["model"].estimators_),
                dtype=np.float64,
            )
            self.assertAlmostEqual(row["prediction"], float(per_row.mean()), places=9)
            half_width = row["uncertainty"]["half_width"]
            expected_half_width = max(
                float(per_row.std(ddof=1)) * float(bundle["conformal_q90"]), 1e-6
            )
            self.assertAlmostEqual(half_width, expected_half_width, places=9)


if __name__ == "__main__":
    unittest.main()
