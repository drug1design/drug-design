"""Compatibility entry point for importing a real ChEMBL export."""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    script = Path(__file__).with_name("import_chembl.py")
    runpy.run_path(str(script), run_name="__main__")
