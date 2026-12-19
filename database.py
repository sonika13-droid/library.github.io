"""SQLite connection boundary and transactional migration of v1 and v2 files."""
import json
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from services import DAYS

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf8")
BASE_TABLES = ("books", "students", "issues", "audit_log")
TABLES = (*BASE_TABLES, "reservations")
UPGRADE = Path(__file__).with_name("schema_v4.sql").read_text(encoding="utf8")


def upgrade(db: sqlite3.Connection) -> None:
    """Add copy condition fields only when absent, preserving older issue rows."""
    db.execute("BEGIN IMMEDIATE")
    existing = {r[1] for r in db.execute("PRAGMA table_info(issues)")}
    for statement in UPGRADE.split(";"):
        sql = statement.strip()
        if not sql or (sql.startswith("ALTER TABLE") and sql.split()[5] in existing):
            continue
        db.execute(sql)
    db.commit()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def audit(db: sqlite3.Connection, entity: str, key: str | int, action: str, **details) -> None:
    db.execute("""INSERT INTO audit_log(entity,entity_id,action,details,timestamp)
                  VALUES(?,?,?,?,?)""", (entity, str(key), action, json.dumps(details), now()))


def migrate(db: sqlite3.Connection) -> None:
    """Rebuild only legacy schemas. Roll back on any inconsistency."""
    db.execute("BEGIN IMMEDIATE")
    if db.execute("PRAGMA user_version").fetchone()[0] >= 3:
        db.commit()
        return
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    rows = []
    if "issues" in tables:
        columns = {r[1] for r in db.execute("PRAGMA table_info(issues)")}
        known = {"issue_id","student_name","book_title","status","issue_date","manual",
                 "due_date","deleted_at","return_date","book_id","student_id"}
        if columns - known:
            raise ValueError("Unrecognized issue columns. Original database preserved.")
        rows = [dict(r) for r in db.execute("SELECT * FROM issues ORDER BY issue_id")]
        db.execute("ALTER TABLE issues RENAME TO legacy_issues")
    statements = [s.strip() for s in SCHEMA.split(";") if s.strip()]
    for sql in statements:
        if sql.startswith("CREATE TABLE"):
            db.execute(sql)
    for kind, label in (("book_id","book_title"), ("student_id","student_name")):
        names = {}
        for r in rows:
            if r.get(kind):
                names.setdefault(r[label].strip().casefold(), set()).add(r[kind])
        labels = {}
        unresolved = {}
        for r in rows:
            name = r[label].strip().casefold()
            options = names.get(name, set())
            if not r.get(kind):
                r[kind] = next(iter(options)) if len(options)==1 else unresolved.setdefault(name, uuid4().hex)
            labels[r[kind]] = r[label]
        counts = Counter(r["book_id"] for r in rows if r["status"]!="Returned" and not r.get("deleted_at"))
        for key, value in labels.items():
            if kind == "book_id":
                total = max(1,counts[key])
                db.execute("INSERT INTO books(book_id,title,total_copies,available_copies) VALUES(?,?,?,?)",
                           (key,value,total,total-counts[key]))
                audit(db,"books",key,"migrate",copies=total)
            else:
                db.execute("INSERT INTO students(student_id,name) VALUES(?,?)",(key,value))
                audit(db,"students",key,"migrate")
    for r in rows:
        r["due_date"] = r.get("due_date") or str(date.fromisoformat(r["issue_date"])+timedelta(days=DAYS))
        r["manual"] = int(bool(r.get("manual") or r["status"]=="Overdue"))
        r.setdefault("return_date",None)
        r.setdefault("deleted_at",None)
        db.execute("""INSERT INTO issues(issue_id,student_name,book_title,issue_date,status,
            book_id,student_id,due_date,manual,return_date,deleted_at) VALUES
            (:issue_id,:student_name,:book_title,:issue_date,:status,:book_id,:student_id,
             :due_date,:manual,:return_date,:deleted_at)""",r)
    if "activity" in tables:
        db.execute("""INSERT INTO audit_log(entity,entity_id,action,details,timestamp)
            SELECT 'issues',issue_id,event,'{}',occurred_at FROM activity ORDER BY id""")
        db.execute("DROP TABLE activity")
    if "issues" in tables:
        if db.execute("SELECT count(*) FROM issues").fetchone()[0] != len(rows):
            raise ValueError("Migration count mismatch")
        db.execute("DROP TABLE legacy_issues")
    for sql in statements:
        if sql.startswith(("CREATE INDEX","PRAGMA user_version")):
            db.execute(sql)
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Migration could not link every loan")
    db.commit()


@contextmanager
def connection(path: Path, write: bool = False) -> Iterator[sqlite3.Connection]:
    """Serialize stock checks and writes. Read operations share a snapshot."""
    with closing(sqlite3.connect(path, timeout=8)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > 4:
            raise ValueError("Database version is newer than this application")
        if version < 3:
            migrate(db)
        if version < 4:
            upgrade(db)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def session(write: bool = False):
    """Resolve the configured path at request time, including in test fixtures."""
    import api
    return connection(api.DB, write)
