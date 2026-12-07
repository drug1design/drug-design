# DTI Screening Platform - Project Structure

## Overview
Professional project structure for Drug-Target Interaction Screening Platform.

## Directory Structure

```
dti-platform/
├── .env.example              # Environment variables template
├── .gitignore                # Git ignore rules
├── docker-compose.yml        # Docker orchestration
├── README.md                 # Project documentation
├── PROJECT_STRUCTURE.md      # This file
│
├── backend/                  # FastAPI Backend
│   ├── .dockerignore         # Docker ignore rules
│   ├── Dockerfile            # Backend container image
│   ├── pyproject.toml        # Python project configuration
│   ├── requirements.txt      # Python dependencies
│   ├── run.py                # Application entry point
│   ├── schema.sql            # Database schema
│   │
│   ├── app/                  # Application package
│   │   ├── __init__.py       # Package initialization
│   │   ├── config.py         # Configuration settings
│   │   ├── main.py           # FastAPI application
│   │   ├── models.py         # SQLAlchemy ORM models
│   │   ├── schemas.py        # Pydantic schemas
│   │   │
│   │   ├── core/             # Core modules
│   │   │   ├── __init__.py
│   │   │   ├── database.py   # Database connection
│   │   │   └── security.py   # Security utilities
│   │   │
│   │   ├── routers/          # API endpoints
│   │   │   ├── __init__.py
│   │   │   ├── activities.py
│   │   │   ├── compounds.py
│   │   │   ├── prediction.py
│   │   │   ├── proteins.py
│   │   │   └── stats.py
│   │   │
│   │   ├── services/         # Business logic
│   │   │   ├── __init__.py
│   │   │   └── prediction_service.py
│   │   │
│   │   └── utils/            # Utility functions
│   │       ├── __init__.py
│   │       └── helpers.py
│   │
│   ├── scripts/              # Utility scripts
│   │   └── import_chembl.py  # Data import script
│   │
│   └── data/                 # Data directory
│       └── dti.db            # SQLite database (gitignored)
│
├── frontend/                 # React Frontend
│   ├── .dockerignore         # Docker ignore rules
│   ├── Dockerfile            # Frontend container image
│   ├── .eslintrc.cjs         # ESLint configuration
│   ├── .prettierrc           # Prettier configuration
│   ├── index.html            # HTML template
│   ├── package.json          # Node dependencies
│   ├── vite.config.js        # Vite configuration
│   │
│   ├── src/                  # Source code
│   │   ├── api.js            # API client
│   │   ├── index.css         # Global styles
│   │   ├── main.jsx          # Application entry
│   │   │
│   │   ├── components/       # Reusable components
│   │   │   ├── __init__.py
│   │   │   ├── Button.jsx
│   │   │   ├── Card.jsx
│   │   │   └── Table.jsx
│   │   │
│   │   ├── pages/            # Page components
│   │   │   ├── Home.jsx
│   │   │   ├── Predict.jsx
│   │   │   ├── Compounds.jsx
│   │   │   ├── Proteins.jsx
│   │   │   └── Activities.jsx
│   │   │
│   │   └── hooks/            # Custom React hooks
│   │       ├── __init__.py
│   │       └── useApi.js
│   │
│   └── public/               # Static assets
│       └── favicon.ico
│
└── files/                    # Standalone files
    └── dti-website.html      # Single-file version
```

## Key Design Principles

1. **Separation of Concerns**: Backend and frontend are completely separate
2. **Modularity**: Each module has a single responsibility
3. **Scalability**: Structure supports easy addition of new features
4. **Professional Standards**: Follows industry best practices

## Backend Architecture

- **FastAPI**: Modern, fast web framework
- **SQLAlchemy**: ORM for database operations
- **Pydantic**: Data validation and serialization
- **Routers**: Organized API endpoints by domain
- **Services**: Business logic separated from routes
- **Core**: Shared utilities and configurations

## Frontend Architecture

- **React**: Modern UI library
- **Vite**: Fast build tool and dev server
- **Components**: Reusable UI elements
- **Pages**: Route-level components
- **Hooks**: Custom React logic
- **API**: Centralized API client

## Environment Variables

See `.env.example` for required environment variables.

## Docker Deployment

Use `docker-compose.yml` for containerized deployment.

## Development

- Backend: `cd backend && python run.py`
- Frontend: `cd frontend && npm run dev`
