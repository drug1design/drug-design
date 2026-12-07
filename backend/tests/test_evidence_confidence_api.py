import sqlite3
import unittest
from unittest.mock import patch

from app import main


class EvidenceConfidenceApiTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE proteins (
              id INTEGER PRIMARY KEY, chembl_id TEXT, pdb_id TEXT, fasta TEXT
            );
            CREATE TABLE compounds (
              id INTEGER PRIMARY KEY, chembl_id TEXT, name TEXT, smiles TEXT
            );
            CREATE TABLE activities (
              id INTEGER PRIMARY KEY, compound_id INTEGER, protein_id INTEGER,
              assay_chembl_id TEXT, assay_type TEXT, standard_units TEXT,
              pchembl_value REAL, document_year INTEGER, document_journal TEXT
            );
            INSERT INTO proteins VALUES (1, 'CHEMBL203', '1M17', NULL);
            INSERT INTO compounds VALUES (1, 'CHEMBL_SINGLE', 'Single', 'C');
            INSERT INTO compounds VALUES (2, 'CHEMBL_MULTI', 'Multi', 'CC');
            INSERT INTO compounds VALUES (3, 'CHEMBL_UNKNOWN_SOURCE', 'No source', 'CCC');
            INSERT INTO activities VALUES (1, 1, 1, 'A1', 'B', 'nM', 9.0, 2020, 'Journal A');
            INSERT INTO activities VALUES (2, 2, 1, 'A2', 'B', 'nM', 8.0, 2020, 'Journal A');
            INSERT INTO activities VALUES (3, 2, 1, 'A3', 'B', 'nM', 8.2, 2021, 'Journal B');
            INSERT INTO activities VALUES (4, 3, 1, 'A4', 'B', 'nM', 7.0, 2020, NULL);
            INSERT INTO activities VALUES (5, 3, 1, 'A5', 'B', 'nM', 7.1, 2021, NULL);
            """
        )
        self.database_patch = patch("app.main.db", return_value=self.connection)
        self.model_patch = patch("app.main.model_status", return_value={"available": False})
        self.database_patch.start()
        self.model_patch.start()
        self.addCleanup(self.database_patch.stop)
        self.addCleanup(self.model_patch.stop)
        self.addCleanup(self.connection.close)

    def test_individual_screening_excludes_single_measurement_pairs(self):
        result = main.predict(
            main.PredictRequest(
                input_type="protein",
                value="CHEMBL203",
                top_n=10,
            ),
            exclude_single_measurement=True,
        )

        self.assertEqual(
            [item["chembl_id"] for item in result["results"]],
            ["CHEMBL_MULTI", "CHEMBL_UNKNOWN_SOURCE"],
        )
        self.assertTrue(all(not item["evidence_confidence"]["single_measurement"] for item in result["results"]))

    def test_batch_screening_excludes_single_measurement_pairs(self):
        result = main.batch_predict(
            main.BatchRequest(
                compounds=[
                    "CHEMBL_SINGLE",
                    "CHEMBL_MULTI",
                    "CHEMBL_UNKNOWN_SOURCE",
                ],
                protein="CHEMBL203",
                top_n=10,
            ),
            exclude_single_measurement=True,
        )

        self.assertEqual(
            [item["chembl_id"] for item in result["results"]],
            ["CHEMBL_MULTI", "CHEMBL_UNKNOWN_SOURCE"],
        )

    def test_screening_order_remains_descending_by_pchembl(self):
        expected = [
            row["chembl_id"]
            for row in self.connection.execute(
                """
                SELECT c.chembl_id, MAX(a.pchembl_value) AS affinity
                FROM activities a JOIN compounds c ON c.id = a.compound_id
                WHERE a.protein_id = 1 AND a.pchembl_value IS NOT NULL
                GROUP BY c.id ORDER BY affinity DESC LIMIT 10
                """
            ).fetchall()
        ]
        result = main.predict(
            main.PredictRequest(
                input_type="protein",
                value="CHEMBL203",
                top_n=10,
            )
        )

        self.assertEqual([item["chembl_id"] for item in result["results"]], expected)


if __name__ == "__main__":
    unittest.main()
