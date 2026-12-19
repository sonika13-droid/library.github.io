"""HTTP routes for circulation, reporting and recovery."""
import logging
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, ContextManager
from fastapi import APIRouter, HTTPException, Query, Response
from database import connection
from models import Batch, Issue
from services import DAYS, RATE, FIELDS, Filters, enrich, export, select, stats

router = APIRouter()
log = logging.getLogger("library")
FilterQuery = Annotated[Filters, Query()]


def session(write: bool = False) -> ContextManager[sqlite3.Connection]:
    """Resolve the entry point's database path at request time."""
    import api
    return connection(api.DB, write)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(db: sqlite3.Connection, issue_id: int, deleted: bool = False) -> dict:
    """Return the stored status for edits, never the derived value."""
    row = db.execute("SELECT * FROM issues WHERE issue_id=? AND (deleted_at IS NOT NULL)=?",
                     (issue_id, deleted)).fetchone()
    if not row:
        raise HTTPException(404, "Loan not found. Refresh the register.")
    return dict(row)


def audit(db: sqlite3.Connection, uid: int, event: str) -> None:
    db.execute("INSERT INTO activity(issue_id,event,occurred_at) VALUES(?,?,?)",
               (uid, event, now()))
    log.info("%s loan %d", event, uid)


def filtered(f: Filters) -> list[dict]:
    with session() as db:
        rows = db.execute("""SELECT * FROM issues WHERE (deleted_at IS NOT NULL)=?
            AND issue_date BETWEEN ? AND ?""",
            (f.deleted, str(f.start or date.min), str(f.end or date.max)))
        return select([enrich(dict(r)) for r in rows], f)


@router.get("/health")
def health() -> dict:
    """Check SQLite availability and share the current lending policy."""
    with session() as db:
        db.execute("SELECT issue_id FROM issues LIMIT 1")
    return dict(status="ok", loan_days=DAYS, daily_fee=float(RATE), fields=FIELDS)


@router.get("/activity")
def activity(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)) -> list:
    """Newest events first, including deleted records."""
    with session() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM activity ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))]


class Page(Filters):
    """No default limit so existing GET clients still receive every record."""
    limit: int | None = Query(None, ge=1, le=500)
    offset: int = Query(0, ge=0)


@router.get("/issues")
def records(response: Response, f: Annotated[Page, Query()]) -> list:
    rows = filtered(f)
    response.headers["X-Total-Count"] = str(len(rows))
    return rows[f.offset:None if f.limit is None else f.offset + f.limit]


@router.get("/stats")
def summary(f: FilterQuery) -> dict:
    return stats(filtered(f))


@router.get("/issues/export")
def download(f: FilterQuery) -> Response:
    return Response(export(filtered(f)), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="loans.csv"'})


@router.get("/issues/{issue_id}")
def read(issue_id: int) -> dict:
    with session() as db:
        return enrich(fetch(db, issue_id))


def save(issue: Issue, uid: int | None = None) -> dict:
    """Keep optional metadata when legacy clients update only four fields."""
    with session(True) as db:
        old = fetch(db, uid) if uid is not None else {}
        data = issue.model_dump(mode="json")
        for field in ("student_id", "book_id", "manual", "due_date"):
            if field in old and field not in issue.model_fields_set:
                if field != "due_date" or old["issue_date"] == data["issue_date"]:
                    data[field] = old[field]
        data["due_date"] = data["due_date"] or str(issue.issue_date + timedelta(days=DAYS))
        if issue.status == "Overdue":
            data["manual"] = True
        data["return_date"] = None
        if issue.status == "Returned":
            data["return_date"] = old.get("return_date") if old.get("status") == "Returned" else now()
        if uid is None:
            uid = db.execute("""INSERT INTO issues
                (student_name,student_id,book_title,book_id,issue_date,due_date,status,manual,return_date)
                VALUES (:student_name,:student_id,:book_title,:book_id,:issue_date,:due_date,
                        :status,:manual,:return_date)""", data).lastrowid
            audit(db, uid, "create")
        else:
            db.execute("""UPDATE issues SET student_name=:student_name,student_id=:student_id,
                book_title=:book_title,book_id=:book_id,issue_date=:issue_date,due_date=:due_date,
                status=:status,manual=:manual,return_date=:return_date WHERE issue_id=:uid""",
                dict(data, uid=uid))
            audit(db, uid, "update")
        return enrich(fetch(db, uid))


@router.post("/issues", status_code=201)
def create(issue: Issue) -> dict:
    return save(issue)


@router.put("/issues/{issue_id}")
def update(issue_id: int, issue: Issue) -> dict:
    return save(issue, issue_id)


@router.post("/bulk")
def bulk(batch: Batch) -> list:
    """All selected changes succeed together or roll back together."""
    result = []
    with session(True) as db:
        for uid in dict.fromkeys(batch.ids):
            row = fetch(db, uid, batch.action == "restore")
            if batch.action == "return":
                if row["status"] != "Returned":
                    db.execute("UPDATE issues SET status='Returned',return_date=?,manual=0 WHERE issue_id=?",
                               (now(), uid))
                    audit(db, uid, "return")
            else:
                db.execute("UPDATE issues SET deleted_at=? WHERE issue_id=?",
                           (now() if batch.action == "delete" else None, uid))
                audit(db, uid, batch.action)
            result.append(enrich(fetch(db, uid, batch.action == "delete")))
    return result


@router.post("/issues/{issue_id}/return")
def mark_returned(issue_id: int) -> dict:
    return bulk(Batch(action="return", ids=[issue_id]))[0]


@router.post("/issues/{issue_id}/restore")
def restore(issue_id: int) -> dict:
    return bulk(Batch(action="restore", ids=[issue_id]))[0]


@router.delete("/issues/{issue_id}", status_code=204)
def delete(issue_id: int) -> None:
    bulk(Batch(action="delete", ids=[issue_id]))
