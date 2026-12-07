import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.db import SCHEMA_PATH
from scripts.chembl_api import ChEMBLRequestError
from scripts.import_chembl_api import (
    MOLECULE_BATCH_SIZE,
    load_checkpoint,
    get_molecule_properties,
    process_activity_page,
    process_target_metadata,
    run_import,
)


class MockChEMBLClient:
    def __init__(self, activity_pages):
        self.activity_pages = activity_pages
        self.activity_cursors = []
        self.target_requests = 0
        self.molecule_requests = 0

    def get_json(self, path, params=None):
        params = params or {}
        if path == "target/CHEMBL_TEST.json":
            self.target_requests += 1
            return {
                "target_chembl_id": "CHEMBL_TEST",
                "pref_name": "Test target",
                "organism": "Homo sapiens",
                "target_type": "SINGLE PROTEIN",
                "target_components": [
                    {
                        "accession": "P12345",
                        "target_component_xrefs": [
                            {"xref_src_db": "PDB", "xref_id": "1ABC"}
                        ],
                    }
                ],
            }
        if path == "activity.json":
            cursor = params.get("activity_id__gt")
            self.activity_cursors.append(cursor)
            return self.activity_pages[cursor]
        if path == "molecule.json":
            self.molecule_requests += 1
            molecule_ids = params["molecule_chembl_id__in"].split(",")
            return {
                "molecules": [
                    {
                        "molecule_chembl_id": molecule_id,
                        "pref_name": f"Name {molecule_id}",
                        "max_phase": 2,
                        "molecule_properties": {
                            "full_mwt": "300.5",
                            "alogp": "2.1",
                            "num_ro5_violations": 0,
                        },
                    }
                    for molecule_id in molecule_ids
                ]
            }
        raise AssertionError(f"Unexpected API path: {path}")

    def get_text(self, _url):
        return ">sp|P12345|TEST\nSEQUENCE"


def activity(activity_id, molecule_id):
    return {
        "activity_id": activity_id,
        "molecule_chembl_id": molecule_id,
        "molecule_pref_name": None,
        "canonical_smiles": "CCO",
        "assay_chembl_id": f"CHEMBL_ASSAY_{activity_id}",
        "assay_description": "Mock assay",
        "assay_type": "B",
        "target_organism": "Homo sapiens",
        "assay_variant_mutation": None,
        "standard_type": "IC50",
        "standard_relation": "=",
        "standard_value": "10",
        "standard_units": "nM",
        "pchembl_value": "7.0",
        "document_year": 2020,
        "document_journal": "Test journal",
    }


class ChemblApiImportTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )
        self.target = {"target_chembl_id": "CHEMBL_TEST"}

    def tearDown(self):
        self.connection.close()

    @staticmethod
    def one_page(activity_rows):
        return {
            None: {
                "activities": activity_rows,
                "page_meta": {
                    "limit": 500,
                    "offset": 0,
                    "next": None,
                    "total_count": len(activity_rows),
                },
            }
        }

    def test_importing_same_page_twice_is_idempotent(self):
        client = MockChEMBLClient(self.one_page([activity(101, "CHEMBL_MOL")]))
        state = {
            "target_loaded": False,
            "next_activity_id": None,
            "complete": False,
            "enrichment_warnings": [],
        }
        process_target_metadata(
            self.connection,
            client,
            "CHEMBL_TEST",
            state,
            self.target,
        )
        first = process_activity_page(
            self.connection, client, "CHEMBL_TEST", state, 500
        )
        state.update(next_activity_id=None, complete=False)
        second = process_activity_page(
            self.connection, client, "CHEMBL_TEST", state, 500
        )

        self.assertEqual(first["activities_added"], 1)
        self.assertEqual(second["activities_added"], 0)
        self.assertEqual(second["activities_skipped"], 1)
        self.assertEqual(client.molecule_requests, 1)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
            1,
        )
        self.assertEqual(
            tuple(
                self.connection.execute(
                    "SELECT molecular_weight, alogp, ro5_violations FROM compounds"
                ).fetchone()
            ),
            (300.5, 2.1, 0),
        )

    def test_unavailable_optional_properties_are_not_requested_repeatedly(self):
        class MissingPropertiesClient(MockChEMBLClient):
            def get_json(self, path, params=None):
                if path == "molecule.json":
                    self.molecule_requests += 1
                    molecule_ids = params["molecule_chembl_id__in"].split(",")
                    return {
                        "molecules": [
                            {
                                "molecule_chembl_id": molecule_id,
                                "molecule_properties": {},
                            }
                            for molecule_id in molecule_ids
                        ]
                    }
                return super().get_json(path, params)

        client = MissingPropertiesClient(
            self.one_page([activity(111, "CHEMBL_MOL_MISSING_PROPERTIES")])
        )
        state = {
            "target_loaded": False,
            "next_activity_id": None,
            "complete": False,
            "enrichment_warnings": [],
        }
        process_target_metadata(
            self.connection,
            client,
            "CHEMBL_TEST",
            state,
            self.target,
        )
        process_activity_page(self.connection, client, "CHEMBL_TEST", state, 500)
        state.update(next_activity_id=None, complete=False)
        process_activity_page(self.connection, client, "CHEMBL_TEST", state, 500)

        self.assertEqual(client.molecule_requests, 1)
        self.assertEqual(
            self.connection.execute(
                "SELECT chembl_properties_checked FROM compounds"
            ).fetchone()[0],
            1,
        )

    def test_completed_molecule_batches_survive_network_failure(self):
        activities = [
            activity(index, f"CHEMBL_MOL_{index}")
            for index in range(MOLECULE_BATCH_SIZE + 1)
        ]
        pages = self.one_page(activities)

        class FailingSecondBatchClient(MockChEMBLClient):
            def __init__(self, activity_pages):
                super().__init__(activity_pages)
                self.request_count = 0

            def get_json(self, path, params=None):
                if path == "molecule.json":
                    self.request_count += 1
                    if self.request_count == 2:
                        raise ChEMBLRequestError("temporary network error")
                return super().get_json(path, params)

        state = {
            "target_loaded": False,
            "next_activity_id": None,
            "complete": False,
            "enrichment_warnings": [],
        }
        process_target_metadata(
            self.connection,
            MockChEMBLClient(pages),
            "CHEMBL_TEST",
            state,
            self.target,
        )

        with self.assertRaises(ChEMBLRequestError):
            process_activity_page(
                self.connection,
                FailingSecondBatchClient(pages),
                "CHEMBL_TEST",
                state,
                MOLECULE_BATCH_SIZE + 1,
            )

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM compounds").fetchone()[0],
            MOLECULE_BATCH_SIZE,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
            0,
        )

        retry = process_activity_page(
            self.connection,
            MockChEMBLClient(pages),
            "CHEMBL_TEST",
            state,
            MOLECULE_BATCH_SIZE + 1,
        )
        self.assertEqual(retry["activities_added"], MOLECULE_BATCH_SIZE + 1)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM compounds").fetchone()[0],
            MOLECULE_BATCH_SIZE + 1,
        )

    def test_large_molecule_metadata_request_splits_after_server_error(self):
        class SplitClient:
            def __init__(self):
                self.request_sizes = []

            def get_json(self, path, params=None):
                self.assert_path(path)
                molecule_ids = params["molecule_chembl_id__in"].split(",")
                self.request_sizes.append(len(molecule_ids))
                if len(molecule_ids) > 2:
                    raise ChEMBLRequestError("HTTP 500", status_code=500)
                return {
                    "molecules": [
                        {
                            "molecule_chembl_id": molecule_id,
                            "molecule_properties": {"full_mwt": "300"},
                        }
                        for molecule_id in molecule_ids
                    ]
                }

            @staticmethod
            def assert_path(path):
                if path != "molecule.json":
                    raise AssertionError(f"Unexpected API path: {path}")

        client = SplitClient()
        properties = get_molecule_properties(
            client,
            ["CHEMBL_1", "CHEMBL_2", "CHEMBL_3", "CHEMBL_4"],
        )

        self.assertEqual(set(properties), {"CHEMBL_1", "CHEMBL_2", "CHEMBL_3", "CHEMBL_4"})
        self.assertEqual(client.request_sizes, [4, 2, 2])

    def test_target_detail_error_falls_back_to_paginated_target_record(self):
        class FallbackClient(MockChEMBLClient):
            def get_json(self, path, params=None):
                if path == "target/CHEMBL_TEST.json":
                    raise ChEMBLRequestError("HTTP 500", status_code=500)
                if path == "target.json":
                    return {
                        "targets": [
                            {
                                "target_chembl_id": "CHEMBL_TEST",
                                "pref_name": "Test target",
                                "organism": "Homo sapiens",
                                "target_type": "SINGLE PROTEIN",
                                "target_components": [
                                    {
                                        "accession": "P12345",
                                        "target_component_xrefs": [
                                            {"xref_src_db": "PDB", "xref_id": "1ABC"}
                                        ],
                                    }
                                ],
                            }
                        ],
                        "page_meta": {"total_count": 1},
                    }
                return super().get_json(path, params)

        client = FallbackClient(self.one_page([]))
        state = {
            "target_loaded": False,
            "next_activity_id": None,
            "complete": False,
            "enrichment_warnings": [],
        }
        added, skipped = process_target_metadata(
            self.connection,
            client,
            "CHEMBL_TEST",
            state,
            self.target,
        )

        row = self.connection.execute(
            "SELECT uniprot_id, pdb_id FROM proteins WHERE chembl_id = 'CHEMBL_TEST'"
        ).fetchone()
        self.assertEqual((added, skipped), (1, 0))
        self.assertEqual(tuple(row), ("P12345", "1ABC"))
        self.assertTrue(state["target_loaded"])
        self.assertTrue(any("detail request failed" in item for item in state["enrichment_warnings"]))

    def test_checkpoint_resumes_at_next_activity_page(self):
        pages = {
            None: {
                "activities": [activity(201, "CHEMBL_MOL_1")],
                "page_meta": {
                    "next": "next-page",
                    "total_count": 2,
                },
            },
            201: {
                "activities": [activity(202, "CHEMBL_MOL_2")],
                "page_meta": {
                    "next": None,
                    "total_count": 1,
                },
            },
        }
        client = MockChEMBLClient(pages)
        with tempfile.TemporaryDirectory() as temp_dir:
            checkpoint_path = Path(temp_dir) / "checkpoint.json"
            target_ids = ["CHEMBL_TEST"]
            checkpoint = load_checkpoint(checkpoint_path, target_ids)
            first = run_import(
                self.connection,
                client,
                [self.target],
                checkpoint,
                checkpoint_path,
                max_pages=1,
                max_targets=1,
                page_size=1,
            )
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            second = run_import(
                self.connection,
                client,
                [self.target],
                checkpoint,
                checkpoint_path,
                max_pages=1,
                max_targets=1,
                page_size=1,
            )

        self.assertEqual(first["pages"], 1)
        self.assertEqual(second["pages"], 1)
        self.assertEqual(client.activity_cursors, [None, 201])
        self.assertEqual(client.target_requests, 1)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
            2,
        )


if __name__ == "__main__":
    unittest.main()
