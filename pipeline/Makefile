# GNU make; works on Linux/macOS and on Windows (cmd, PowerShell, Git Bash).
# Run from this folder (make curate) or from the repo root (make -C pipeline curate).
# Override the interpreter with: make PYTHON=/path/to/python ...
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
else
PYTHON ?= python3
endif

BACKEND_SCRIPTS := ../backend/scripts
ARGS ?=

.PHONY: curate test

# Import a ChEMBL CSV/Excel export into backend/data/dti.db.
# Options go through ARGS, e.g. make curate ARGS="--csv path/to/export.csv".
# Warning: ARGS="--reset" deletes the existing database before importing.
curate:
	$(PYTHON) $(BACKEND_SCRIPTS)/import_chembl.py $(ARGS)

test:
	$(PYTHON) -m compileall -q $(BACKEND_SCRIPTS)
