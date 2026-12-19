"""SQLite transactions and idempotent migration from the original five fields."""
import sqlite3
from contextlib import closing, contextmanager
from collections.abc import Iterator
from pathlib import Path
from services import DAYS

COLUMNS = {"student_id": "TEXT", "book_id": "TEXT", "due_date": "TEXT",
           "return_date": "TEXT", "deleted_at": "TEXT", "manual": "INTEGER DEFAULT 0"}


def migrate(db: sqlite3.Connection) -> None:
    """Serialize schema changes so two simultaneous first visits are safe."""
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS issues (
        issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_name TEXT NOT NULL CHECK(length(trim(student_name)) > 0),
        book_title TEXT NOT NULL CHECK(length(trim(book_title)) > 0),
        issue_date TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('Issued','Returned','Overdue')))""")
    existing = {r[1] for r in db.execute("PRAGMA table_info(issues)")}
    for name, kind in COLUMNS.items():
        if name not in existing:
            db.execute(f"ALTER TABLE issues ADD COLUMN {name} {kind}")
    db.execute("UPDATE issues SET due_date=date(issue_date, ?) WHERE due_date IS NULL",
               (f"+{DAYS} days",))
    for key in ("student_name", "book_title", "status"):
        db.execute(f"CREATE INDEX IF NOT EXISTS idx_{key} ON issues({key})")
    db.execute("""CREATE TABLE IF NOT EXISTS activity (
        id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL,
        event TEXT NOT NULL, occurred_at TEXT NOT NULL)""")
    db.execute("PRAGMA user_version=2")
    db.commit()


@contextmanager
def connection(path: Path, write: bool = False) -> Iterator[sqlite3.Connection]:
    """Commit successful writes, roll back failed batches and close promptly."""
    with closing(sqlite3.connect(path, timeout=8)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        if db.execute("PRAGMA user_version").fetchone()[0] < 2 or not set(COLUMNS).issubset(
                r[1] for r in db.execute("PRAGMA table_info(issues)")):
            migrate(db)
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
