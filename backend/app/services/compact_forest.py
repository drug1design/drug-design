"""Memory-light copies of the served random-forest bundles.

Unpickling a scikit-learn forest needs roughly twice its final size while it
loads, plus scikit-learn itself. For the KIBA bundle that is over 500 MB, more
than a 512 MB host has. The compact form stores the same trees as flat arrays in
an .npz file and walks them with numpy, so predictions are identical and
scikit-learn is never imported.

Files are written by scripts/compact_baseline_models.py and committed, because the
Vercel deployment ships them without the .joblib bundles or scikit-learn. Run the
script again after retraining. When a file is missing or was made from another
version of its .joblib bundle, dti_baseline falls back to the .joblib file.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

_TREE_ARRAYS = ("feature", "threshold", "left", "right", "value", "roots")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class CompactForest:
    def __init__(self, feature, threshold, left, right, value, roots):
        self.feature = feature
        self.threshold = threshold
        self.left = left
        self.right = right
        self.value = value
        self.roots = roots

    @classmethod
    def from_sklearn(cls, model) -> "CompactForest":
        trees = [estimator.tree_ for estimator in model.estimators_]
        if any(tree.n_outputs != 1 for tree in trees):
            raise ValueError("Only single-output regression forests can be compacted.")
        counts = [tree.node_count for tree in trees]
        roots = np.concatenate(([0], np.cumsum(counts)[:-1])).astype(np.int32)

        def children(name):
            # Leaves are -1 within a tree; -1 stays -1 once offsets are applied.
            return np.concatenate([
                np.where(getattr(tree, name) < 0, -1, getattr(tree, name) + root)
                for tree, root in zip(trees, roots)
            ]).astype(np.int32)

        return cls(
            feature=np.concatenate([tree.feature for tree in trees]).astype(np.int16),
            threshold=np.concatenate([tree.threshold for tree in trees]),
            left=children("children_left"),
            right=children("children_right"),
            value=np.concatenate([tree.value[:, 0, 0] for tree in trees]),
            roots=roots,
        )

    def tree_values(self, X: np.ndarray) -> np.ndarray:
        """Return each tree's prediction, shaped (trees, rows)."""
        X = np.asarray(X, dtype=np.float32)
        nodes = np.repeat(self.roots, len(X))
        rows = np.tile(np.arange(len(X)), len(self.roots))
        active = np.flatnonzero(self.left[nodes] >= 0)
        while len(active):
            current = nodes[active]
            goes_left = X[rows[active], self.feature[current]] <= self.threshold[current]
            following = np.where(goes_left, self.left[current], self.right[current])
            nodes[active] = following
            active = active[self.left[following] >= 0]
        return self.value[nodes].reshape(len(self.roots), len(X))


def save_bundle(bundle: dict, source: Path, target: Path) -> None:
    forest = CompactForest.from_sklearn(bundle["model"])
    arrays = {f"tree_{name}": getattr(forest, name) for name in _TREE_ARRAYS}
    metadata = {}
    for key, value in bundle.items():
        if key == "model":
            continue
        if isinstance(value, np.ndarray) and value.dtype != object:
            arrays[f"array_{key}"] = value
        else:
            metadata[key] = value
    metadata_json = json.dumps(
        {"source_sha256": file_sha256(source), "bundle": metadata},
        default=lambda item: item.tolist(),  # numpy scalars and arrays
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(target, metadata=np.array(metadata_json), **arrays)


def load_bundle(source: Path, target: Path) -> dict | None:
    """Load a compact bundle, or None when it is absent or older than its source."""
    if not target.is_file():
        return None
    with np.load(target, allow_pickle=False) as stored:
        metadata = json.loads(str(stored["metadata"]))
        if source.is_file() and metadata["source_sha256"] != file_sha256(source):
            return None
        bundle = metadata["bundle"]
        for name in stored.files:
            if name.startswith("array_"):
                bundle[name.removeprefix("array_")] = stored[name]
        bundle["model"] = CompactForest(**{name: stored[f"tree_{name}"] for name in _TREE_ARRAYS})
    return bundle
