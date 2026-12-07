import sqlite3
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import main
from app.services.chemistry import RDKIT_AVAILABLE


class FunctionalGapTests(unittest.TestCase):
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
              (1, 'CHEMBL_ETHANOL', 'Ethanol', 'CCO', NULL, NULL, NULL, NULL),
              (2, 'CHEMBL_PROPANOL', 'Propanol', 'CCCO', NULL, NULL, NULL, NULL),
              (3, 'CHEMBL_BENZENE', 'Benzene', 'c1ccccc1', NULL, NULL, NULL, NULL),
              (4, 'CHEMBL_INVALID', 'Invalid structure', 'not-a-smiles', NULL, NULL, NULL, NULL);
            INSERT INTO activities VALUES
              (1, 1, 1, 'ASSAY_1', 'EGFR kinase binding', 'B', 'IC50', '=', 10, 'nM', 9.0, 2022, 'Journal A'),
              (2, 2, 1, 'ASSAY_2', 'Transport assay', 'B', 'IC50', '=', 20, 'nM', 8.0, 2021, 'Journal B'),
              (3, 3, 1, 'ASSAY_3', 'Kinase functional screen', 'F', 'Ki', '=', 30, 'nM', 9.5, 2020, 'Journal C');
            """
        )
        self.database_patch = patch("app.main.db", return_value=self.connection)
        self.model_patch = patch("app.main.model_status", return_value={"available": False})
        self.database_patch.start()
        self.model_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.addCleanup(self.model_patch.stop)
        self.addCleanup(self.connection.close)

    def test_unknown_fasta_does_not_fall_back_to_global_compound_ranking(self):
        with self.assertRaises(HTTPException) as raised:
            main.predict(
                main.PredictRequest(
                    input_type="fasta",
                    value=">unmatched\nACDEFGHIKLMNPQRSTVWY",
                )
            )

        self.assertEqual(raised.exception.status_code, 404)

    def test_empty_fasta_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            main.predict(
                main.PredictRequest(input_type="fasta", value=">empty")
            )

        self.assertEqual(raised.exception.status_code, 422)

    def test_unknown_pdb_does_not_fall_back_to_global_compound_ranking(self):
        with self.assertRaises(HTTPException) as raised:
            main.predict(
                main.PredictRequest(input_type="pdb", value="9ZZZ")
            )

        self.assertEqual(raised.exception.status_code, 404)

    def test_activity_search_and_minimum_pchembl_filter_rows_and_total(self):
        result = main.activities(
            q="kinase",
            min_pchembl=8.5,
            standard_type="IC50",
            limit=25,
            offset=0,
        )

        self.assertEqual(result["total"], 1)
        self.assertEqual([item["id"] for item in result["items"]], [1])

    @unittest.skipUnless(RDKIT_AVAILABLE, "RDKit is unavailable")
    def test_compound_detail_calculates_chemical_descriptors(self):
        result = main.compound_detail("CHEMBL_ETHANOL")

        self.assertTrue(result["chemistry_status"]["available"])
        self.assertEqual(result["tpsa"], 20.23)
        self.assertEqual(result["hbd"], 1)
        self.assertEqual(result["hba"], 1)
        self.assertEqual(result["rotatable_bonds"], 0)

    @unittest.skipUnless(RDKIT_AVAILABLE, "RDKit is unavailable")
    def test_invalid_stored_smiles_is_reported_as_unavailable(self):
        result = main.compound_detail("CHEMBL_INVALID")

        self.assertFalse(result["chemistry_status"]["available"])
        self.assertIsNotNone(result["chemistry_status"]["reason"])
        self.assertIsNone(result["tpsa"])

    @unittest.skipUnless(RDKIT_AVAILABLE, "RDKit is unavailable")
    def test_similar_compounds_uses_morgan_fingerprint_tanimoto(self):
        result = main.similar_compounds("CHEMBL_ETHANOL", limit=10)

        self.assertEqual(result["method"], "Morgan fingerprint Tanimoto")
        self.assertTrue(result["available"])
        self.assertEqual(result["items"][0]["chembl_id"], "CHEMBL_PROPANOL")
        self.assertGreater(result["items"][0]["similarity"], 0)


if __name__ == "__main__":
    unittest.main()
