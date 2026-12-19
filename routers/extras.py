"""Atomic demo import, copy condition reports and first-come-first-served holds."""
import os
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from database import audit, now, session
from models import Book, IDENTIFIER, Issue, Record, Student
from routers.issues import fetch, store_issue
from seed import generate
from services import DAYS, RATE, catalog_write, enrich, get_record

router = APIRouter(tags=["Library extras"])
DEMO = os.getenv("LIBRARY_DEMO") == "1"


class Reservation(Record):
    student_id: str = Field(pattern=IDENTIFIER)
    book_id: str = Field(pattern=IDENTIFIER)


class CopyReport(Record):
    condition: Literal["Lost", "Damaged", "Recovered"]
    replacement_cost: float = Field(0, ge=0, le=1_000_000, allow_inf_nan=False)


@router.get("/reservations")
def waitlist(book_id: str | None = None, student_id: str | None = None) -> list:
    """Rank before filtering by student so positions reflect the entire queue."""
    with session() as db:
        rows = db.execute("""SELECT r.*,b.title,s.name,b.available_copies,
            row_number() OVER (PARTITION BY r.book_id ORDER BY r.reservation_id) AS position
            FROM reservations r JOIN books b USING(book_id) JOIN students s USING(student_id)
            WHERE (? IS NULL OR r.book_id=?) ORDER BY r.reservation_id""", (book_id, book_id))
        return [dict(r, ready=r["position"]<=r["available_copies"]) for r in rows
                if student_id is None or r["student_id"]==student_id]


@router.post("/reservations", status_code=201)
def reserve(item: Reservation) -> dict:
    with session(True) as db:
        book = get_record(db, "books", item.book_id)
        get_record(db, "students", item.student_id)
        pair = (item.book_id, item.student_id)
        if db.execute("SELECT 1 FROM reservations WHERE book_id=? AND student_id=?",pair).fetchone():
            raise HTTPException(409,"This student is already on the waitlist.")
        if db.execute("""SELECT 1 FROM issues WHERE book_id=? AND student_id=?
                AND status!='Returned' AND deleted_at IS NULL""",pair).fetchone():
            raise HTTPException(409,"This student already holds the book.")
        waiting = db.execute("SELECT count(*) FROM reservations WHERE book_id=?", (item.book_id,)).fetchone()[0]
        if book["available_copies"] > waiting:
            raise HTTPException(409,"A copy is available. Issue the book directly.")
        uid = db.execute("INSERT INTO reservations(book_id,student_id,created_at) VALUES(?,?,?)",
                         (*pair,now())).lastrowid
        audit(db,"reservations",uid,"create",**item.model_dump())
        return dict(reservation_id=uid,position=waiting+1,**item.model_dump())


@router.delete("/reservations/{uid}",status_code=204)
def cancel(uid: int) -> None:
    with session(True) as db:
        row = db.execute("DELETE FROM reservations WHERE reservation_id=? RETURNING *",(uid,)).fetchone()
        if not row:
            raise HTTPException(404,"This reservation is no longer active.")
        audit(db,"reservations",uid,"cancel",book_id=row["book_id"],student_id=row["student_id"])


@router.post("/issues/{uid}/condition")
def condition(uid: int, report: CopyReport) -> dict:
    """Keep a missing or damaged copy checked out until explicitly cleared."""
    with session(True) as db:
        old = fetch(db,uid)
        if old["status"]=="Returned":
            raise HTTPException(409,"Select an open loan to report a missing or damaged copy.")
        cleared = report.condition=="Recovered"
        if cleared and not old["condition"]:
            raise HTTPException(409,"There is no open report for this loan.")
        value = None if cleared else report.condition
        cost = 0.0 if cleared else round(report.replacement_cost,2)
        db.execute("UPDATE issues SET condition=?,replacement_cost=? WHERE issue_id=?",(value,cost,uid))
        audit(db,"issues",uid,"condition",condition=report.condition,replacement_cost=cost,
              previous=old["condition"],previous_estimate=old["replacement_cost"])
        return enrich(fetch(db,uid))


@router.post("/admin/seed")
def seed_library(demo: bool = False, append: bool = False) -> dict:
    """One transaction plus a persistent marker makes reruns safe even after edits."""
    if demo != DEMO:
        raise HTTPException(409,"Wrong target. Check the demo flag and API port.")
    with session(True) as db:
        if db.execute("SELECT 1 FROM audit_log WHERE entity='demo' AND action='seed'").fetchone():
            return {"created":False,"message":"Demo already initialized. No records changed."}
        if not append and any(db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()
                              for t in ("books","students","issues","audit_log")):
            raise HTTPException(409,"Nonempty library. Run .\\run.ps1 -Demo for isolated examples.")
        books, students, loans = generate(date.today(),DAYS)
        for book in books:
            catalog_write(db,Book(**book))
        for student in students:
            catalog_write(db,Student(**student))
        for loan in loans:
            returned = loan.pop("returned")
            issue = Issue(**loan)
            record = store_issue(db,issue)
            if returned:
                late = max(0,(date.fromisoformat(returned)-issue.due_date).days)
                db.execute("""UPDATE issues SET return_date=?, fine_amount=?, fine_paid=?
                           WHERE issue_id=?""", (returned+"T12:00:00+00:00",float(round(late*RATE,2)),
                                                 int(late>0),record["issue_id"]))
        counts = dict(books=len(books),students=len(students),loans=len(loans))
        audit(db,"demo","v1","seed",**counts)
        return dict(created=True,message=f"Loaded {len(books)} books, {len(students)} students and {len(loans)} loans.",
                    **counts)
