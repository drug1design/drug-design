import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.backup_sqlite import create_backup


class SQLiteBackupTests(unittest.TestCase):
    def test_backup_copies_database_and_retains_only_recent_generated_backups(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database_path = root / "source.db"
            backup_dir = root / "backups"
            connection = sqlite3.connect(database_path)
            try:
                connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
                connection.execute("INSERT INTO sample (value) VALUES ('preserved')")
                connection.commit()
            finally:
                connection.close()

            (backup_dir / "notes.txt").parent.mkdir(parents=True)
            (backup_dir / "notes.txt").write_text("keep this file", encoding="utf-8")
            created = [
                create_backup(database_path, backup_dir, keep=2)
                for _ in range(3)
            ]

            self.assertTrue(created[-1].is_file())
            self.assertEqual(len(list(backup_dir.glob("dti-*.sqlite3"))), 2)
            self.assertEqual((backup_dir / "notes.txt").read_text(encoding="utf-8"), "keep this file")
            backup = sqlite3.connect(created[-1])
            try:
                value = backup.execute("SELECT value FROM sample").fetchone()[0]
                integrity = backup.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                backup.close()
            self.assertEqual(value, "preserved")
            self.assertEqual(integrity, "ok")

    def test_missing_database_is_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with self.assertRaises(FileNotFoundError):
                create_backup(root / "missing.db", root / "backups", keep=1)

    def test_retention_count_must_be_positive(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            database_path = root / "source.db"
            connection = sqlite3.connect(database_path)
            connection.close()
            with self.assertRaises(ValueError):
                create_backup(database_path, root / "backups", keep=0)


if __name__ == "__main__":
    unittest.main()
