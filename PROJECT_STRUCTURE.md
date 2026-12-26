# DTI Screening Platform - Project Structure

This file describes the files tracked in this repository. Local-only folders
(`.venv/`, `node_modules/`, `frontend/dist/`, `backend/backups/`, caches) are
not listed.

## Directory Structure

```
dti-platform/
├── .env.example                  # Environment variables template
├── .gitignore
├── .github/workflows/ci.yml      # CI: backend compileall + pytest, pipeline check, frontend test + build
├── API_ROUTES.md                 # Routes registered in backend/app/main.py
├── PROJECT_STRUCTURE.md          # This file
├── README.md
├── docker-compose.yml
├── requirements.txt              # Dependencies for the Davis research pipeline in src/
│
├── backend/                      # FastAPI backend (SQLite via the sqlite3 module)
│   ├── .dockerignore
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements.txt          # Runtime dependencies
│   ├── requirements-dev.txt      # Runtime + test dependencies (pytest, httpx2)
│   ├── run.py                    # Entry point: starts app.main:app with uvicorn
│   │                             # (also still contains an older http.server handler that __main__ does not use)
│   ├── schema.sql                # SQLite schema
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── __main__.py           # `python -m app` -> app/server.py
│   │   ├── config.py             # Settings (pydantic-settings)
│   │   ├── db.py                 # DB_PATH, SCHEMA_PATH, connect(), init_db()
│   │   ├── evidence_confidence_config.py
│   │   ├── main.py               # FastAPI application; all API routes are defined here
│   │   ├── server.py             # Standalone http.server variant of the API
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   └── security.py       # Password hashing
│   │   └── services/
│   │       ├── __init__.py
│   │       ├── chemistry.py      # SMILES validation, RDKit descriptors, similarity ranking
│   │       ├── dti_baseline.py   # Loads and serves the random-forest DTI baselines
│   │       ├── evidence_confidence.py
│   │       └── target_reporting.py
│   │
│   ├── scripts/
│   │   ├── analyze_evidence_confidence.py
│   │   ├── backup_sqlite.py      # Create and retain SQLite backups
│   │   ├── benchmark_dti_models.py
│   │   ├── benchmark_tdc_deep.py
│   │   ├── case_study_egfr.py
│   │   ├── chembl_api.py         # Rate-limited ChEMBL / UniProt HTTP client
│   │   ├── compare_davis_protein_encoders.py
│   │   ├── import_chembl.py      # Import a ChEMBL CSV/Excel export into SQLite
│   │   ├── import_chembl_api.py  # Incremental import of selected targets from the ChEMBL API
│   │   ├── load_chembl.py        # Compatibility wrapper around import_chembl.py
│   │   ├── select_chembl_targets.py
│   │   ├── build_activity_dataset.py   # merge + clean ChEMBL, DAVIS, BindingDB_Kd
│   │   ├── train_dti_classifier.py  # served measured active/inactive classifier
│   │   ├── train_dti_deep_learning.py  # retired, below chance
│   │   ├── train_served_davis.py
│   │   ├── train_tdc_baseline.py
│   │   ├── train_tox21_model.py
│   │   └── verify_evidence_confidence.py
│   │
│   ├── tests/                    # pytest suite (test_*.py)
│   │
│   ├── data/
│   │   ├── dti.db                # SQLite database (tracked)
│   │   ├── admet/tox21.csv.gz
│   │   └── tdc/                  # bindingdb_kd.tab, davis.tab, kiba.tab, README.md
│   │
│   ├── models/
│   │   ├── baseline/             # *_random_forest.joblib, davis_served.joblib, metrics JSON
│   │   ├── research/             # PyTorch checkpoints per TDC dataset
│   │   ├── dti_classifier.joblib # measured active/inactive classifier
│   │   ├── tox21_model.joblib    # 12 per-assay forests
│   │   └── *_metrics.json
│   │
│   └── reports/
│       └── evidence_confidence_analysis.json
│
├── frontend/                     # React 18 + Vite
│   ├── .dockerignore
│   ├── .eslintrc.cjs
│   ├── .prettierrc
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js
│   ├── public/video/             # hero-loop.mp4, hero-poster.jpg, intro.mp4
│   └── src/
│       ├── main.jsx              # Entry; react-router-dom
│       ├── DrugDesignApp.jsx     # Root component; maps page -> screen
│       ├── api.js                # API client (VITE_API_URL or /api)
│       ├── i18n.jsx              # Language context
│       ├── index.css
│       ├── drug-design.css
│       ├── lib/utils.js
│       ├── components/
│       │   ├── Shell.jsx         # Sidebar, breadcrumb bar, footer
│       │   ├── ui.jsx            # Small shared building blocks (Stats, KV, ...)
│       │   ├── Icons.jsx
│       │   ├── Viewer.jsx        # 3Dmol structure viewer
│       │   ├── EvidenceConfidenceBadge.jsx
│       │   ├── ResearchFooter.jsx
│       │   ├── Tox21Screen.jsx
│       │   ├── Button.jsx, Card.jsx, Table.jsx   # not imported by any page
│       │   └── __init__.py
│       ├── hooks/
│       │   ├── useApi.js         # not imported by any page
│       │   └── __init__.py
│       ├── pages/
│       │   ├── Overview.jsx
│       │   ├── Targets.jsx
│       │   ├── Compounds.jsx
│       │   ├── Bioactivity.jsx
│       │   ├── Screening.jsx
│       │   ├── Admet.jsx
│       │   ├── Evaluation.jsx
│       │   └── ApiReference.jsx
│       └── *.test.js(x)          # Vitest tests next to the code they cover
│
├── pipeline/
│   └── Makefile                  # make curate / make test (Linux, macOS, Windows)
│
├── src/                          # Davis research pipeline
│   ├── data/
│   │   ├── fetch_davis.py        # Fetch Davis via PyTDC -> data/raw/
│   │   └── clean_davis.py        # Validate, canonicalize, summarize, split
│   ├── baselines/run_baselines.py
│   └── evaluation/
│       ├── metrics.py
│       ├── run_rf_cold_splits.py
│       └── fair_protein_encoder_comparison.py
│
├── data/                         # Davis data (davis.tab, raw/, processed/)
├── reports/                      # Outputs of src/ (data_report.md, baseline and encoder results, warning lists)
└── docs/                         # Runbook, security, workspace, data licenses, validation plan, target selection, EGFR case study
```

## Backend

- **FastAPI** application in `backend/app/main.py`; routes are registered on
  the app directly (see `API_ROUTES.md`).
- **SQLite** through the standard `sqlite3` module (`app/db.py`); there is no ORM.
- **Pydantic / pydantic-settings** for request bodies and configuration.
- **Services** in `app/services/` hold chemistry, model-serving and reporting logic.

## Frontend

- **React 18** with **Vite** and **react-router-dom**.
- Screens live in `src/pages/`, shared pieces in `src/components/`.
- Tests run with **Vitest** (`npm test`).

## Environment Variables

See `.env.example`.

## Docker Deployment

`docker-compose.yml` builds `backend/Dockerfile` and `frontend/Dockerfile`.

## Development

- Backend: `cd backend && python run.py`
- Backend tests: `cd backend && python -m pytest tests -q`
- Frontend: `cd frontend && npm run dev`
- Frontend tests: `cd frontend && npm test`
