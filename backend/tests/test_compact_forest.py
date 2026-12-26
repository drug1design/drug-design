import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
