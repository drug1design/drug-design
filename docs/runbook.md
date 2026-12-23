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

1. `cd backend && python3 scripts/build_activity_dataset.py`
   Writes `data/processed/activity_dataset.csv` and `reports/activity_dataset_cleaning.json`.
2. `python3 scripts/train_dti_classifier.py`
   Writes `backend/models/dti_classifier.joblib` and its metrics manifest. Takes
   about 15 minutes on four cores; `--skip-splits` fits the serving model only.
3. `python3 scripts/train_tox21_model.py` for the ADMET assay forests.

## Data
- Preserve data/dti.db and model artifacts before updates.
- Never present RDKit or docking as available until a real runtime probe passes.
