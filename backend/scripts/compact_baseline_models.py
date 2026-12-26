"""Write memory-light copies of the served affinity models.

Run it after retraining and commit the result: the Vercel deployment serves these
files instead of the .joblib bundles.
Usage, from backend/: python scripts/compact_baseline_models.py
"""
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import compact_forest, dti_baseline  # noqa: E402


def main() -> None:
    for dataset in ("davis", "kiba", "bindingdb_kd"):
        source = dti_baseline._bundle_path(dataset)
        target = dti_baseline._compact_path(dataset)
        bundle = dti_baseline._load_joblib_bundle(dataset, persist_thresholds=False)
        compact_forest.save_bundle(bundle, source, target)
        print(f"{source.name} -> {target.relative_to(BACKEND_ROOT)} ({target.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
