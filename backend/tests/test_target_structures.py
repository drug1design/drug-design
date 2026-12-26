"""Structures and scientific names on the targets the site serves.

The targets loaded from DAVIS, BindingDB and KIBA arrived with a sequence but
no structure, so their cards showed "No PDB structure available" where the
ChEMBL targets showed a 3D viewer. These tests cover the two scripts that
closed that gap and the state of the committed dataset.
"""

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
from fill_target_structures import parse_resolution, pick_structure  # noqa: E402
from identify_unnamed_targets import clean, crc64  # noqa: E402


def xref(pdb_id, method=None, resolution=None):
    properties = []
    if method:
        properties.append({"key": "Method", "value": method})
    if resolution:
        properties.append({"key": "Resolution", "value": resolution})
    return {"database": "PDB", "id": pdb_id, "properties": properties}


def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


class StructureChoiceTests(unittest.TestCase):
    def test_resolution_is_read_in_angstrom_and_missing_values_sort_last(self):
        self.assertEqual(parse_resolution("2.00 A"), 2.0)
        self.assertEqual(parse_resolution("1.5 A"), 1.5)
        self.assertEqual(parse_resolution(None), float("inf"))
        self.assertEqual(parse_resolution("-"), float("inf"))

    def test_the_sharpest_x_ray_entry_is_chosen(self):
        self.assertEqual(
            pick_structure(
                [
                    xref("1AAA", "X-ray", "2.80 A"),
                    xref("2BBB", "X-ray", "1.40 A"),
                    xref("3CCC", "X-ray", "2.00 A"),
                ]
            ),
            "2BBB",
        )

    def test_x_ray_wins_over_nmr_and_em_whatever_their_order(self):
        self.assertEqual(
            pick_structure([xref("1NMR", "NMR"), xref("2EMM", "EM", "3.20 A"), xref("3XRY", "X-ray", "2.90 A")]),
            "3XRY",
        )

    def test_an_entry_without_a_resolution_is_still_offered(self):
        self.assertEqual(pick_structure([xref("1NMR", "NMR")]), "1NMR")

    def test_non_pdb_cross_references_are_ignored(self):
        self.assertIsNone(pick_structure([{"database": "AlphaFoldDB", "id": "AF-P00533-F1"}]))
        self.assertIsNone(pick_structure([]))
        self.assertIsNone(pick_structure(None))


class SequenceChecksumTests(unittest.TestCase):
    def test_checksum_matches_the_value_uniprot_indexes(self):
        # The CRC64 of the canonical sequence of P28482 (MAP kinase 1).
        sequence = (
            "MAAAAAAGAGPEMVRGQVFDVGPRYTNLSYIGEGAYGMVCSAYDNVNKVRVAIKKISPFEHQTYCQRTLREIKILLRFRHENIIGINDIIRAPTIEQMKDVYIVQDLMETDLYKLLKTQHLSNDHICYFLYQILRGLKYIHSANVLHRDLKPSNLLLNTTCDLKICDFGLARVADPDHDHTGFLTEYVATRWYRAPEIMLNSKGYTKSIDIWSVGCILAEMLSNRPIFPGKHYLDQLNHILGILGSPSQEDLNCIINLKARNYLLSLPHKNKVPWNRLFPNADSKALDLLDKMLTFNPHKRIEVEQALAHPYLEQYYDPSDEPIAEAPFKFDMELDDLPKEKLKELIFEETARFQPGYRS"
        )
        self.assertEqual(crc64(sequence), "E85D0B2A5D2D724E")

    def test_sequences_are_read_without_their_fasta_header_or_line_breaks(self):
        self.assertEqual(clean(">sp|P00000| test\nACDE\nfghi\n"), "ACDEFGHI")
        self.assertEqual(clean(None), "")


class ServedTargetTests(unittest.TestCase):
    """What the committed dataset must hold for the target cards to look right."""

    @classmethod
    def setUpClass(cls):
        cls.connection = connect()

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()

    def test_every_stored_structure_is_a_four_character_pdb_code(self):
        bad = [
            row["pdb_id"]
            for row in self.connection.execute(
                "SELECT pdb_id FROM proteins WHERE pdb_id IS NOT NULL AND TRIM(pdb_id) != ''"
            )
            if len(row["pdb_id"].strip()) != 4 or not row["pdb_id"].strip().isalnum()
        ]
        self.assertEqual(bad, [])

    def test_most_targets_now_carry_a_structure(self):
        total, with_structure = self.connection.execute(
            "SELECT COUNT(*), SUM(pdb_id IS NOT NULL AND TRIM(pdb_id) != '') FROM proteins"
        ).fetchone()
        # The rest are targets UniProt holds no PDB cross-reference for, so
        # there is no experimental structure to show.
        self.assertGreater(with_structure / total, 0.75, "most target cards should show a structure")

    def test_the_loaded_sources_are_not_left_without_structures(self):
        for source in ("davis", "bindingdb_kd", "kiba"):
            with self.subTest(source=source):
                total, with_structure = self.connection.execute(
                    "SELECT COUNT(*), SUM(pdb_id IS NOT NULL AND TRIM(pdb_id) != '') FROM proteins WHERE source = ?",
                    (source,),
                ).fetchone()
                self.assertGreater(with_structure, total * 0.5)

    def test_almost_every_target_carries_a_scientific_name(self):
        total, placeholders = self.connection.execute(
            """
            SELECT COUNT(*),
                   SUM(name LIKE 'Unnamed%' OR name = chembl_id OR name = uniprot_id)
            FROM proteins
            """
        ).fetchone()
        # What is left are BindingDB constructs whose closest Swiss-Prot
        # relative is another species' protein; naming them after it would be a
        # guess, so they keep their source identifier.
        self.assertLess(placeholders / total, 0.05)

    def test_a_target_without_a_name_has_no_accession_to_name_it_by(self):
        named_but_placeholder = self.connection.execute(
            """
            SELECT COUNT(*) FROM proteins
            WHERE (name LIKE 'Unnamed%' OR name = chembl_id OR name = uniprot_id)
              AND uniprot_id IS NOT NULL AND TRIM(uniprot_id) != ''
            """
        ).fetchone()[0]
        self.assertEqual(named_but_placeholder, 0)

    def test_a_target_with_an_accession_also_says_which_organism_it_is_from(self):
        missing = self.connection.execute(
            """
            SELECT COUNT(*) FROM proteins
            WHERE (organism IS NULL OR TRIM(organism) = '')
              AND uniprot_id IS NOT NULL AND TRIM(uniprot_id) != ''
              AND uniprot_id NOT LIKE '%,%'
            """
        ).fetchone()[0]
        self.assertEqual(missing, 0)

    def test_a_structure_is_only_stored_beside_the_accession_it_came_from(self):
        orphans = self.connection.execute(
            """
            SELECT COUNT(*) FROM proteins
            WHERE pdb_id IS NOT NULL AND TRIM(pdb_id) != ''
              AND (uniprot_id IS NULL OR TRIM(uniprot_id) = '')
            """
        ).fetchone()[0]
        self.assertEqual(orphans, 0)


if __name__ == "__main__":
    unittest.main()
