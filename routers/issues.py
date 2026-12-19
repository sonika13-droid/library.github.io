"""HTTP routes for circulation, reporting and recovery."""
import sqlite3
from datetime import date, timedelta
from typing import Annotated
from fastapi import APIRouter, HTTPException, Query, Response
from database import session, now, audit
from models import Batch, Issue
from services import DAYS, RATE, FIELDS, Filters, enrich, export, select, analytics, allocate, link, MAX_LOANS

router = APIRouter()
FilterQuery = Annotated[Filters, Query()]


def fetch(db: sqlite3.Connection, issue_id: int, deleted: bool = False) -> dict:
    """Return the stored status for edits, never the derived value."""
    row = db.execute("SELECT * FROM issues WHERE issue_id=? AND (deleted_at IS NOT NULL)=?",
                     (issue_id, deleted)).fetchone()
    if not row:
        raise HTTPException(404, "Loan not found. Refresh the register.")
    return dict(row)


def filtered(f: Filters, db=None) -> list[dict]:
    if db is None:
        with session() as conn:
            return filtered(f, conn)
    rows = db.execute("""SELECT * FROM issues WHERE (deleted_at IS NOT NULL)=?
            AND issue_date BETWEEN ? AND ?""",
            (f.deleted, str(f.start or date.min), str(f.end or date.max)))
    return select([enrich(dict(r)) for r in rows], f)


@router.get("/health")
def health() -> dict:
    """Check SQLite availability and share the current lending policy."""
    with session() as db:
        db.execute("SELECT issue_id FROM issues LIMIT 1")
    return dict(status="ok", loan_days=DAYS, daily_fee=float(RATE), fields=FIELDS, max_loans=MAX_LOANS)


@router.get("/activity")
def activity(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)) -> list:
    """Newest events first, including deleted records."""
    with session() as db:
        return [dict(r) for r in db.execute(
            "SELECT id,cast(entity_id as INTEGER) AS issue_id,action AS event,timestamp AS occurred_at FROM audit_log WHERE entity='issues' ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))]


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
    with session() as db:
        return analytics(db, filtered(f,db))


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
        return store_issue(db, issue, uid)


def store_issue(db: sqlite3.Connection, issue: Issue, uid: int | None = None) -> dict:
    """Use the caller's transaction for both ordinary loans and demo imports."""
    old = fetch(db, uid) if uid is not None else {}
    if old.get("condition"):
        raise HTTPException(409,"Clear the copy report before changing this loan.")
    data = issue.model_dump(mode="json")
    for field in ("student_id", "book_id", "manual", "due_date", "fine_paid"):
        if field in old and field not in issue.model_fields_set:
            if field != "due_date" or old["issue_date"] == data["issue_date"]:
                data[field] = old[field]
    data["due_date"] = data["due_date"] or str(issue.issue_date + timedelta(days=DAYS))
    if issue.status == "Overdue":
        data["manual"] = True
    for column, field in (("student_id","student_name"),("book_id","book_title")):
        if old and column not in issue.model_fields_set and data[field] != old[field]:
            data[column] = None
    link(db,data,old)
    warning = allocate(db,old,data)
    data["return_date"] = None
    if issue.status == "Returned":
        data["return_date"] = old.get("return_date") if old.get("status") == "Returned" else now()
        data["fine_amount"] = (old["fine_amount"] if old.get("status")=="Returned"
                               else enrich(dict(old))["fine_amount"] if old else 0)
    else:
        data["fine_amount"] = enrich(dict(data))["fine_amount"]
    if uid is None:
        uid = db.execute("""INSERT INTO issues
            (student_name,student_id,book_title,book_id,issue_date,due_date,status,manual,return_date,fine_amount,fine_paid)
            VALUES (:student_name,:student_id,:book_title,:book_id,:issue_date,:due_date,
                    :status,:manual,:return_date,:fine_amount,:fine_paid)""", data).lastrowid
        audit(db, "issues", uid, "create", book_id=data["book_id"], student_id=data["student_id"])
    else:
        db.execute("""UPDATE issues SET student_name=:student_name,student_id=:student_id,
            book_title=:book_title,book_id=:book_id,issue_date=:issue_date,due_date=:due_date,
            status=:status,manual=:manual,return_date=:return_date,
            fine_amount=:fine_amount,fine_paid=:fine_paid WHERE issue_id=:uid""",
            dict(data, uid=uid))
        audit(db, "issues", uid, "update", fields=[k for k in data if data[k]!=old[k]])
    result = enrich(fetch(db, uid))
    if warning:
        result["warning"] = warning
    return result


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
            if row["condition"]:
                raise HTTPException(409,"Resolve the lost or damaged copy before returning or deleting it.")
            target = dict(row)
            if batch.action == "return":
                target["status"] = "Returned"
            else:
                target["deleted_at"] = now() if batch.action=="delete" else None
            warning = allocate(db,row,target)
            if batch.action == "return":
                if row["status"] != "Returned":
                    db.execute("UPDATE issues SET status='Returned',return_date=?,fine_amount=?,manual=0 WHERE issue_id=?",
                               (now(), enrich(dict(row))["fine_amount"], uid))
                    audit(db, "issues", uid, "return")
            else:
                db.execute("UPDATE issues SET deleted_at=? WHERE issue_id=?",
                           (now() if batch.action == "delete" else None, uid))
                audit(db, "issues", uid, batch.action)
            record = enrich(fetch(db, uid, batch.action == "delete"))
            if warning:
                record["warning"] = warning
            result.append(record)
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

@router.post("/issues/{issue_id}/renew")
def renew(issue_id: int) -> dict:
    """Extend an active deadline by one policy period, at most twice."""
    with session(True) as db:
        row = fetch(db,issue_id)
        if row["condition"]:
            raise HTTPException(409,"Clear the copy report before renewal.")
        if db.execute("SELECT 1 FROM reservations WHERE book_id=?",(row["book_id"],)).fetchone():
            raise HTTPException(409,"Another student is waiting for this title.")
        if row["status"]=="Returned" or row["renewal_count"]>=2:
            raise HTTPException(409,"Only open loans with fewer than two renewals can be renewed")
        try:
            deadline = date.fromisoformat(row["due_date"])+timedelta(days=DAYS)
        except OverflowError as exc:
            raise HTTPException(422,"Deadline exceeds calendar range") from exc
        row["due_date"] = str(deadline)
        fee = enrich(row)["fine_amount"]
        db.execute("""UPDATE issues SET due_date=?, renewal_count=renewal_count+1,
                   fine_amount=? WHERE issue_id=?""",(str(deadline),fee,issue_id))
        audit(db,"issues",issue_id,"renew",due_date=str(deadline))
        return enrich(fetch(db,issue_id))
