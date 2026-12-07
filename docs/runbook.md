# Operations Runbook

## Health
- GET /health
- GET /api/stats
- GET /api/model/status

## Restart
1. Start the backend: py -3.14 run.py
2. Start the frontend: npm run dev -- --host 127.0.0.1
3. Verify the frontend proxy at /api/stats.

## Data
- Preserve data/dti.db and model artifacts before updates.
- Never present RDKit or docking as available until a real runtime probe passes.
