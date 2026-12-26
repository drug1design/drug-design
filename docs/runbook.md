# Operations Runbook

## Health
- GET /health
- GET /api/stats
- GET /api/model/status

## Restart
1. Start the backend: `py -3 run.py` on Windows, `python3 run.py` elsewhere
2. Start the frontend: npm run dev -- --host 127.0.0.1
3. Verify the frontend proxy at /api/stats.

## Retraining
The merged activity dataset is a build artifact and is not committed. Rebuild it
before retraining the activity classifier:

1. Optional, to widen target coverage beyond the SQLite snapshot:
   `cd backend && python3 scripts/fetch_chembl_activities.py --max-activities N`
   Pulls pChEMBL-valued human activities from the ChEMBL API, then resolves each
   target to a sequence through UniProt. Resumable; roughly 1,000 activity rows
   per minute. Its output is picked up automatically by the next step.
2. `cd backend && python3 scripts/build_activity_dataset.py`
   Writes `data/processed/activity_dataset.csv` and `reports/activity_dataset_cleaning.json`.
3. `python3 scripts/train_dti_classifier.py`
   Writes `backend/models/dti_classifier.joblib` and its metrics manifest. Takes
   about 20 minutes on four cores and peaks near 13 GB of memory, so run it with
   nothing else heavy on the machine; `--skip-splits` fits the serving model only.
   `reports/dti_classifier_model_search.md` records the configurations that were
   tried and rejected, so a change to the model should start there.
4. `python3 scripts/train_tox21_model.py` for the ADMET assay forests.

## The served dataset
`backend/data/dti.db.gz` is the committed dataset, about 19 MB. The expanded
database is about 147 MB, which is over GitHub's 100 MB file limit, so it is not
tracked: `backend/app/db.py` expands it on first use, into `backend/data/dti.db`
locally and into the instance's temporary disk on Vercel.

To rebuild it from the committed sources:

1. `cd backend && python3 scripts/import_affinity_sources.py`
   Loads DAVIS, BindingDB_Kd and KIBA from `data/tdc/` into `data/dti.db` beside
   the ChEMBL rows, writing each row's origin into a `source` column and keying
   targets by sequence and compounds by canonical SMILES so nothing is
   duplicated. Target names come from UniProt and are cached in
   `data/uniprot_target_names.json`, so a rerun needs no network; pass
   `--offline` to skip UniProt entirely. Takes under a minute.
2. `python3 scripts/identify_unnamed_targets.py`
   Puts a scientific name on the targets BindingDB sends with a sequence but no
   accession, by an exact checksum match in UniProt and otherwise a BLAST search
   of Swiss-Prot at the EBI, accepting only hits at least 95% identical over 80%
   of the sequence. Matches are cached in `data/uniprot_sequence_matches.json`;
   `--offline` uses the cache alone. A full run takes about half an hour, a
   cached one seconds.
3. `python3 scripts/fill_target_structures.py`
   Gives each target a representative PDB entry from its UniProt cross
   references: the sharpest X-ray structure when there is one. It also fills in a
   name or organism that is still missing. Cached in
   `data/uniprot_target_structures.json`; `--offline` uses the cache alone.
4. `python3 -c "import sqlite3; c = sqlite3.connect('data/dti.db'); c.execute('ANALYZE'); c.execute('VACUUM')"`
5. `gzip -9 -c data/dti.db > data/dti.db.gz` and commit the compressed file.

## Data
- Preserve data/dti.db.gz and model artifacts before updates.
- Never present RDKit or docking as available until a real runtime probe passes.
