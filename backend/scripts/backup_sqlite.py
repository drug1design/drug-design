import argparse
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
BACKUP_PATTERN = re.compile(r"^dti-\d{8}T\d{12}Z\.sqlite3$")


def _resolve_path(path: str) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else BACKEND_ROOT / resolved


def create_backup(database_path: Path, backup_dir: Path, keep: int) -> Path:
    if keep < 1:
        raise ValueError("Backup retention count must be at least 1.")
    if not database_path.is_file():
        raise FileNotFoundError("SQLite database not found: {}".format(database_path))

    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = backup_dir / "dti-{}.sqlite3".format(timestamp)

    source = sqlite3.connect(database_path)
    destination = sqlite3.connect(backup_path)
    try:
        source.backup(destination)
        integrity = destination.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError("Backup integrity check failed: {}".format(integrity))
    finally:
        destination.close()
        source.close()

    backups = sorted(
        (
            path
            for path in backup_dir.iterdir()
            if path.is_file() and BACKUP_PATTERN.fullmatch(path.name)
        ),
        key=lambda path: path.name,
        reverse=True,
    )
    for expired_backup in backups[keep:]:
        expired_backup.unlink()

    return backup_path


def main():
    parser = argparse.ArgumentParser(description="Create and retain SQLite database backups.")
    parser.add_argument(
        "--database",
        default=str(BACKEND_ROOT / "data" / "dti.db"),
        help="Path to the SQLite database.",
    )
    parser.add_argument(
        "--backup-dir",
        default=os.getenv("BACKUP_DIR", "backups"),
        help="Directory for timestamped backups.",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=int(os.getenv("BACKUP_RETENTION_COUNT", "7")),
        help="Number of recent backups to retain.",
    )
    args = parser.parse_args()

    backup_path = create_backup(
        _resolve_path(args.database),
        _resolve_path(args.backup_dir),
        args.keep,
    )
    print("Created SQLite backup: {}".format(backup_path))


if __name__ == "__main__":
    main()
