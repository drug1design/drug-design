import gzip
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_DB_PATH = ROOT / "data" / "dti.db"
# The dataset is committed compressed: with DAVIS, BindingDB and KIBA loaded
# beside the ChEMBL rows the database is about 147 MB, over GitHub's 100 MB
# file limit, and it gzips to about 19 MB. It is expanded once, into the
# repository locally and into the instance's temporary disk on Vercel.
COMPRESSED_DB_PATH = ROOT / "data" / "dti.db.gz"


def _expand(target: Path) -> None:
    """Write the committed database to target, through a partial file.

    Several requests can reach a cold instance at once, so the file is built
    under a name of this process's own and moved into place in one step: a
    reader either sees no file or sees a complete one.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(f".{os.getpid()}.partial")
    if COMPRESSED_DB_PATH.is_file():
        with gzip.open(COMPRESSED_DB_PATH, "rb") as packed, partial.open("wb") as handle:
            shutil.copyfileobj(packed, handle, length=4 * 1024 * 1024)
    else:
        shutil.copyfile(BUNDLED_DB_PATH, partial)
    partial.replace(target)


def writable_database_path() -> Path:
    """Return a database file the API can write accounts and sessions to.

    Vercel serves the code from a read-only disk, so each server instance works on
    its own temporary copy. Accounts created there last only as long as that
    instance; the proteins, compounds and activities come from the repository.
    """
    if not os.environ.get("VERCEL"):
        if not BUNDLED_DB_PATH.is_file() and COMPRESSED_DB_PATH.is_file():
            _expand(BUNDLED_DB_PATH)
        return BUNDLED_DB_PATH
    copy = Path(tempfile.gettempdir()) / "dti.db"
    if not copy.exists():
        _expand(copy)
    return copy


DB_PATH = writable_database_path()
SCHEMA_PATH = ROOT / "schema.sql"


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    conn = connect()
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    ensure_compound_columns(conn)
    conn.close()


def ensure_compound_columns(conn: sqlite3.Connection) -> None:
    """Add compound name/identifier columns to databases created before they existed."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(compounds)")}
    for column in ("iupac_name", "inchikey", "name_source"):
        if column not in columns:
            conn.execute(f"ALTER TABLE compounds ADD COLUMN {column} TEXT")
    conn.commit()
