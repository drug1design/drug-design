import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from sklearn.ensemble import RandomForestRegressor

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import compact_forest


class CompactForestTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.X = rng.random((200, 12), dtype=np.float32)
        y = self.X[:, 0] * 3 + self.X[:, 1]
        self.model = RandomForestRegressor(n_estimators=7, random_state=0).fit(self.X, y)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "model.joblib"
        self.source.write_bytes(b"version 1")
        self.target = Path(folder.name) / "compact" / "model.npz"
        self.bundle = {
            "model": self.model,
            "dataset": "davis",
            "conformal_q90": np.float64(1.5),
            "train_fingerprints": np.ones((2, 3), dtype=np.uint8),
        }

    def test_saved_forest_matches_scikit_learn_exactly(self):
        compact_forest.save_bundle(self.bundle, self.source, self.target)
        loaded = compact_forest.load_bundle(self.source, self.target)
        expected = np.stack([tree.predict(self.X) for tree in self.model.estimators_])
        np.testing.assert_array_equal(loaded["model"].tree_values(self.X), expected)
        self.assertEqual(loaded["dataset"], "davis")
        self.assertEqual(loaded["conformal_q90"], 1.5)
        np.testing.assert_array_equal(loaded["train_fingerprints"], self.bundle["train_fingerprints"])

    def test_missing_or_stale_file_is_not_used(self):
        self.assertIsNone(compact_forest.load_bundle(self.source, self.target))
        compact_forest.save_bundle(self.bundle, self.source, self.target)
        self.source.write_bytes(b"version 2")
        self.assertIsNone(compact_forest.load_bundle(self.source, self.target))

    def test_works_without_the_source_bundle(self):
        compact_forest.save_bundle(self.bundle, self.source, self.target)
        self.source.unlink()
        self.assertIsNotNone(compact_forest.load_bundle(self.source, self.target))


class CommittedCompactModelTests(unittest.TestCase):
    def test_committed_files_match_their_joblib_bundles(self):
        from app.services import dti_baseline

        for dataset in ("davis", "kiba", "bindingdb_kd"):
            with self.subTest(dataset=dataset):
                source = dti_baseline._bundle_path(dataset)
                compact = compact_forest.load_bundle(source, dti_baseline._compact_path(dataset))
                self.assertIsNotNone(compact, "Run scripts/compact_baseline_models.py")


class WritableDatabaseTests(unittest.TestCase):
    def test_vercel_uses_a_temporary_copy(self):
        from app import db

        with tempfile.TemporaryDirectory() as folder:
            bundled = Path(folder) / "bundled.db"
            bundled.write_bytes(b"data")
            temporary = Path(folder) / "tmp"
            temporary.mkdir()
            with (
                patch.object(db, "BUNDLED_DB_PATH", bundled),
                patch("tempfile.gettempdir", return_value=str(temporary)),
                patch.dict("os.environ", {"VERCEL": "1"}),
            ):
                path = db.writable_database_path()
            self.assertEqual(path, temporary / "dti.db")
            self.assertEqual(path.read_bytes(), b"data")


if __name__ == "__main__":
    unittest.main()
