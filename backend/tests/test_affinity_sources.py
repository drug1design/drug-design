"""The measured affinity sources loaded beside the ChEMBL rows.

These tests read the database the application actually serves, so they fail if
the committed dataset loses a source or a row's scale is recorded wrongly.
"""

import math
import sqlite3
import sys
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
SCRIPTS = BACKEND_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from app.db import DB_PATH  # noqa: E402
from import_affinity_sources import (  # noqa: E402
    canonical_smiles,
    clean_sequence,
    computed_properties,
    kd_to_pchembl,
    parse_davis_target,
)

EXPECTED_SOURCES = {"chembl", "davis", "bindingdb_kd", "kiba"}


def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


class LabelParsingTests(unittest.TestCase):
    def test_davis_labels_split_into_gene_and_variant(self):
        cases = {
            "AAK1": ("AAK1", None),
            "ABL1(T315I)": ("ABL1", "T315I"),
            "ABL1(F317I)-nonphosphorylated": ("ABL1", "F317I, nonphosphorylated"),
            "CDK4-cyclinD1": ("CDK4", "cyclinD1"),
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(parse_davis_target(label), expected)

    def test_kd_in_nanomolar_becomes_the_log_molar_scale(self):
        self.assertAlmostEqual(kd_to_pchembl(1.0), 9.0)
        self.assertAlmostEqual(kd_to_pchembl(10_000.0), 5.0)
        self.assertIsNone(kd_to_pchembl(0.0))
        self.assertIsNone(kd_to_pchembl(-5.0))

    def test_sequences_and_structures_are_cleaned_before_keying(self):
        self.assertEqual(clean_sequence(">header\nMKTAYIAKQRQISFVKSHFSRQ"), "MKTAYIAKQRQISFVKSHFSRQ")
        self.assertIsNone(clean_sequence("MKT"))
        self.assertEqual(canonical_smiles("C(=O)(O)C"), canonical_smiles("CC(O)=O"))
        self.assertIsNone(canonical_smiles("not-a-molecule"))

    def test_properties_are_calculated_for_compounds_chembl_does_not_carry(self):
        properties = computed_properties("CC(=O)Oc1ccccc1C(=O)O")
        self.assertAlmostEqual(properties["molecular_weight"], 180.16, places=1)
        self.assertEqual(properties["ro5_violations"], 0)
        self.assertTrue(properties["inchikey"].startswith("BSYNRYMUTXBXSQ"))


class LoadedDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = connect()

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()

    def test_every_source_is_present_and_labelled(self):
        rows = {
            row["source"]: row["count"]
            for row in self.connection.execute(
                "SELECT COALESCE(source, 'chembl') AS source, COUNT(*) AS count FROM activities GROUP BY 1"
            )
        }
        self.assertEqual(set(rows), EXPECTED_SOURCES)
        for source, count in rows.items():
            with self.subTest(source=source):
                self.assertGreater(count, 1000, f"{source} contributed almost nothing")

    def test_the_chembl_rows_are_untouched(self):
        counts = self.connection.execute(
            "SELECT COUNT(*) FROM activities WHERE COALESCE(source, 'chembl') = 'chembl'"
        ).fetchone()[0]
        self.assertEqual(counts, 100558)
        compounds = self.connection.execute(
            "SELECT COUNT(*) FROM compounds WHERE COALESCE(source, 'chembl') = 'chembl'"
        ).fetchone()[0]
        self.assertEqual(compounds, 50295)

    def test_kd_rows_carry_their_log_molar_value_and_kiba_rows_do_not(self):
        for row in self.connection.execute(
            """
            SELECT standard_value, standard_units, pchembl_value
            FROM activities WHERE source IN ('davis', 'bindingdb_kd') LIMIT 500
            """
        ):
            self.assertEqual(row["standard_units"], "nM")
            self.assertAlmostEqual(
                row["pchembl_value"], 9.0 - math.log10(row["standard_value"]), places=6
            )
        kiba_with_pchembl = self.connection.execute(
            "SELECT COUNT(*) FROM activities WHERE source = 'kiba' AND pchembl_value IS NOT NULL"
        ).fetchone()[0]
        self.assertEqual(
            kiba_with_pchembl,
            0,
            "a KIBA score is not a -log10 molar affinity and must not be served as one",
        )

    def test_loaded_targets_carry_a_sequence_and_a_name(self):
        rows = self.connection.execute(
            """
            SELECT chembl_id, name, fasta FROM proteins
            WHERE COALESCE(source, 'chembl') != 'chembl'
            """
        ).fetchall()
        self.assertGreater(len(rows), 1000)
        for row in rows:
            self.assertTrue(row["fasta"], f"{row['chembl_id']} has no sequence")
            self.assertTrue(row["name"], f"{row['chembl_id']} has no name")

    def test_no_pair_is_recorded_twice_within_one_loaded_source(self):
        """ChEMBL records a pair once per assay, so only the loaded sources are checked."""
        duplicates = self.connection.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT compound_id, protein_id, source, COUNT(*) AS rows
                FROM activities WHERE COALESCE(source, 'chembl') != 'chembl'
                GROUP BY compound_id, protein_id, source HAVING rows > 1
            )
            """
        ).fetchone()[0]
        self.assertEqual(duplicates, 0)


if __name__ == "__main__":
    unittest.main()
