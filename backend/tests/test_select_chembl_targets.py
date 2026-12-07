import csv
import tempfile
import unittest
from pathlib import Path

from scripts.select_chembl_targets import (
    new_checkpoint,
    select_targets,
    write_selection,
)


class MockSelectionClient:
    def __init__(self):
        self.counts = {
            "CHEMBL_OLD": 50,
            "CHEMBL_A": 100,
            "CHEMBL_B": 200,
            "CHEMBL_C": 99,
        }

    def get_json(self, path, params=None):
        params = params or {}
        if path == "activity.json":
            target_id = params["target_chembl_id"]
            return {"page_meta": {"total_count": self.counts[target_id]}}
        if path == "target.json":
            return {
                "targets": [
                    {
                        "target_chembl_id": target_id,
                        "pref_name": target_id,
                        "organism": "Homo sapiens",
                        "target_type": "SINGLE PROTEIN",
                    }
                    for target_id in ("CHEMBL_A", "CHEMBL_B", "CHEMBL_C")
                ],
                "page_meta": {"total_count": 3},
            }
        raise AssertionError(f"Unexpected API path: {path}")


class SelectChemblTargetsTests(unittest.TestCase):
    def test_selects_by_threshold_and_retains_existing_targets(self):
        existing = [
            {
                "chembl_id": "CHEMBL_OLD",
                "name": "Existing target",
                "organism": "Homo sapiens",
                "target_type": "SINGLE PROTEIN",
            }
        ]
        checkpoint = new_checkpoint(existing, 100, 2)

        with tempfile.TemporaryDirectory() as temp_dir:
            checkpoint_path = Path(temp_dir) / "checkpoint.json"
            complete = select_targets(
                MockSelectionClient(),
                checkpoint,
                checkpoint_path,
                batch_size=10,
                page_size=100,
            )
            json_path = Path(temp_dir) / "targets.json"
            csv_path = Path(temp_dir) / "targets.csv"
            targets = write_selection(checkpoint, json_path, csv_path)
            csv_rows = list(
                csv.DictReader(csv_path.open(encoding="utf-8-sig", newline=""))
            )

        self.assertTrue(complete)
        self.assertEqual(
            {target["target_chembl_id"] for target in targets},
            {"CHEMBL_A", "CHEMBL_B", "CHEMBL_OLD"},
        )
        old = next(
            target for target in targets
            if target["target_chembl_id"] == "CHEMBL_OLD"
        )
        self.assertEqual(old["selection_basis"], "existing_database_retained")
        self.assertEqual(old["pchembl_activity_count"], 50)
        self.assertEqual(len(csv_rows), 3)


if __name__ == "__main__":
    unittest.main()
