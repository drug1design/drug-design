from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    API_HOST: str = "127.0.0.1"
    API_PORT: int = Field(default=8000, ge=1, le=65535)
    DATABASE_URL: str = "sqlite:///./data/dti.db"
    CORS_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"
    DEBUG: bool = False
    API_DOCS_ENABLED: bool = False
    # The ADMET endpoint used to need a torch runtime, so it defaulted off to
    # keep deployment images small. The assay classifiers are scikit-learn
    # forests now, which the API already loads, so it serves by default.
    ENABLE_TOX21: bool = True
    # This database snapshot has no recorded ChEMBL release or extraction date.
    chembl_version: str = ""
    chembl_download_date: str = ""
    SESSION_TTL_HOURS: int = Field(default=8, gt=0)
    SESSION_COOKIE_NAME: str = "dti_session"
    SESSION_COOKIE_SECURE: bool = True
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "120/minute"
    RATE_LIMIT_AUTH: str = "5/minute"
    TRUST_PROXY_HEADERS: bool = False
    BACKUP_DIR: str = "backups"
    BACKUP_RETENTION_COUNT: int = Field(default=7, ge=1)
    LOG_LEVEL: str = "INFO"

settings = Settings()
