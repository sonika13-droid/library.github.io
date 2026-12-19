"""Local database explorer, snapshots and read-only reporting."""
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date, datetime
from fastapi import APIRouter, HTTPException, Query, Response, UploadFile
from database import SCHEMA, BASE_TABLES, TABLES, audit, session
from routers.extras import Reservation
from models import Book, Console, Issue, Student
from services import enrich, export, matches

router = APIRouter(tags=["Administration"])


def check_table(name: str) -> None:
    """Only constant application table names may be interpolated."""
    if name not in TABLES:
        raise HTTPException(404,"Unknown table")


@router.get("/search")
def search(q: str = Query(min_length=1,max_length=200)) -> dict:
    with session() as db:
        result = {}
        for table in ("books","students","issues"):
            sql = f"SELECT * FROM {table}"
            if table=="issues":
                sql += " WHERE deleted_at IS NULL"
            result[table] = [enrich(dict(r)) if table=="issues" else dict(r)
                             for r in db.execute(sql) if matches(dict(r),q)]
        return result


@router.get("/audit")
def events(limit: int = Query(100,ge=1,le=500), offset: int = Query(0,ge=0)) -> list:
    with session() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ? OFFSET ?",(limit,offset))]


@router.get("/admin/tables")
def tables() -> list:
    with session() as db:
        return [dict(name=name,row_count=db.execute(f"SELECT count(*) FROM {name}").fetchone()[0],
                     columns=[dict(r) for r in db.execute("SELECT * FROM pragma_table_info(?)",(name,))])
                for name in TABLES]


@router.get("/admin/table/{name}")
def table(name: str, response: Response, limit: int = Query(50,ge=1,le=500),
          offset: int = Query(0,ge=0)) -> list:
    check_table(name)
    with session() as db:
        response.headers["X-Total-Count"] = str(db.execute(f"SELECT count(*) FROM {name}").fetchone()[0])
        return [dict(r) for r in db.execute(f"SELECT * FROM {name} ORDER BY 1 LIMIT ? OFFSET ?",(limit,offset))]


@router.get("/export/{table}.csv")
def csv_download(table: str) -> Response:
    check_table(table)
    with session() as db:
        cursor = db.execute(f"SELECT * FROM {table}")
        fields = [item[0] for item in cursor.description]
        content = export([dict(r) for r in cursor],fields)
    return Response(content,media_type="text/csv",headers={
        "Content-Disposition":f'attachment; filename="{table}.csv"'})


def allow_read(action, arg1, arg2, database, source) -> int:
    """SQLite checks each compiled operation, including nested subqueries."""
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and arg1 in TABLES:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and arg2 in {
        "count","sum","min","max","avg","total","round","abs","coalesce","nullif","ifnull",
        "lower","upper","length","trim","substr","like","date","datetime","strftime",
        "julianday","group_concat","typeof","replace","unixepoch","cast"}:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


@router.post("/admin/query")
def query(payload: Console) -> dict:
    """Run one SELECT with SQLite's own statement parser and a one-second budget."""
    if not re.match(r"(?i)^select\b",payload.sql):
        raise HTTPException(422,"Enter one SELECT statement")
    with session() as db:
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,250000)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN,100)
        deadline = time.monotonic()+1
        db.set_authorizer(allow_read)
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),500)
        try:
            cursor = db.execute(payload.sql)
            columns = [c[0] for c in cursor.description]
            rows = []
            size = 0
            for _ in range(payload.limit):
                row = cursor.fetchone()
                if row is None:
                    break
                values = [v.hex() if isinstance(v,bytes) else v for v in row]
                size += sum(len(str(v)) for v in values)
                if size>2_000_000:
                    raise HTTPException(422,"Result too large. Select fewer columns or rows.")
                rows.append(values)
            return dict(columns=columns,rows=rows)
        except (sqlite3.Error,UnicodeError) as exc:
            raise HTTPException(422,f"Read-only query failed: {exc}") from exc
        finally:
            db.set_authorizer(None)
            db.set_progress_handler(None,0)


@router.get("/admin/backup")
def backup() -> Response:
    """SQLite online backup includes committed WAL pages."""
    with TemporaryDirectory() as folder:
        path = Path(folder)/"library.db"
        with session() as db, closing(sqlite3.connect(path)) as dest:
            db.backup(dest)
        return Response(path.read_bytes(),media_type="application/octet-stream",
                        headers={"Content-Disposition":'attachment; filename="library.db"'})


def validate_record(name: str, row: dict) -> None:
    """Validate typed values before importing into the trusted local schema."""
    if name=="books":
        Book.model_validate({k:row[k] for k in Book.model_fields})
    elif name=="students":
        Student.model_validate(row)
    elif name=="reservations":
        Reservation(book_id=row["book_id"],student_id=row["student_id"])
        datetime.fromisoformat(row["created_at"])
    elif name=="issues":
        Issue.model_validate({k:row[k] for k in Issue.model_fields})
        date.fromisoformat(row["due_date"])
        for field in ("deleted_at","return_date"):
            if row[field]:
                datetime.fromisoformat(row[field])


@router.post("/admin/restore")
def restore(file: UploadFile) -> dict:
    """Copy data only, never SQL objects, from a checked v3 or v4 backup. Roll back on failure."""
    data = file.file.read(50_000_001)
    if len(data)>50_000_000 or not data.startswith(b"SQLite format 3\x00"):
        raise HTTPException(422,"Expected a SQLite backup up to 50 MB")
    try:
        with TemporaryDirectory() as folder, session(True) as db:
            path = Path(folder)/"incoming.db"
            path.write_bytes(data)
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as src:
                src.row_factory = sqlite3.Row
                src.execute("PRAGMA trusted_schema=OFF")
                deadline = time.monotonic()+10
                src.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
                sql = """SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'
                         ORDER BY name"""
                version = src.execute("PRAGMA user_version").fetchone()[0]
                expected = db.execute(sql).fetchall()
                if version == 3:
                    with closing(sqlite3.connect(":memory:")) as baseline:
                        baseline.row_factory = sqlite3.Row
                        baseline.executescript(SCHEMA)
                        expected = baseline.execute(sql).fetchall()
                if (version not in (3,4) or
                    src.execute(sql).fetchall()!=expected or
                    src.execute("PRAGMA quick_check").fetchone()[0]!="ok"):
                    raise ValueError("Incompatible snapshot")
                for name in reversed(TABLES):
                    db.execute(f"DELETE FROM {name}")
                for name in (BASE_TABLES if version==3 else TABLES):
                    for row in src.execute(f"SELECT * FROM {name}"):
                        row = dict(row)
                        if version==3 and name=="issues":
                            row.update(condition=None,replacement_cost=0)
                        validate_record(name,row)
                        marks = ",".join("?" for _ in row)
                        db.execute(f"INSERT INTO {name} VALUES({marks})",tuple(row.values()))
                if db.execute("""SELECT 1 FROM books b WHERE total_copies-available_copies !=
                    (SELECT count(*) FROM issues i WHERE i.book_id=b.book_id
                    AND status!='Returned' AND deleted_at IS NULL) LIMIT 1""").fetchone():
                    raise ValueError("Stock mismatch")
                audit(db,"database","library.db","restore",bytes=len(data))
        return {"restored":True}
    except (ValueError,TypeError,sqlite3.Error) as exc:
        raise HTTPException(422,"Invalid or incompatible version 3 or 4 backup. Nothing changed.") from exc
