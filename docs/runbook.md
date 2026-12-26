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
5. `python3 scripts/train_served_davis.py` for the DAVIS affinity regressor. It
   measures all three splits itself, so `served_metrics.json` is written from
   that run and never copied from a report. Follow it with
   `python3 scripts/compact_baseline_models.py`, or the compact bundles the
   serverless deployment reads will still hold the previous forest.

## Data
- Preserve data/dti.db and model artifacts before updates.
- Never present RDKit or docking as available until a real runtime probe passes.
