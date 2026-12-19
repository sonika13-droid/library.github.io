"""Calendar rules, filtering, summaries and safe spreadsheet export."""
import csv
import io
import os
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Literal
import sqlite3
from uuid import uuid4
from models import Book, Student
from fastapi import HTTPException
from pydantic import BaseModel, Field
from models import Status

MAX_LOANS = int(os.getenv("MAX_LOANS","3"))
if MAX_LOANS < 1:
    raise ValueError("MAX_LOANS must be positive")
DAYS = int(os.getenv("LOAN_DAYS", "14"))
RATE = Decimal(os.getenv("DAILY_FEE", "2.00"))
if not 1 <= DAYS <= 3650 or not RATE.is_finite() or not 0 <= RATE <= 100000:
    raise ValueError("Check LOAN_DAYS (1–3650) and DAILY_FEE (0–100000)")

FIELDS = ("issue_id", "student_name", "student_id", "book_title", "book_id",
          "issue_date", "due_date", "status", "days_overdue", "late_fee",
          "return_date", "deleted_at", "manual", "renewal_count", "fine_amount", "fine_paid",
          "condition", "replacement_cost")


class Filters(BaseModel):
    """Use the same selection for CSV, pages and statistics."""
    q: str = Field("", max_length=200)
    status: Status | None = None
    start: date | None = None
    end: date | None = None
    deleted: bool = False
    sort: str = "issue_date"
    order: Literal["asc", "desc"] = "desc"


def enrich(row: dict) -> dict:
    """Derive today's effective status without overwriting manual choices."""
    late = max(0, (date.today() - date.fromisoformat(row["due_date"])).days)
    if late and row["status"] == "Issued" and not row["manual"]:
        row["status"] = "Overdue"
    row["manual"] = bool(row["manual"])
    row["days_overdue"] = late if row["status"] == "Overdue" else 0
    row["late_fee"] = float(round(RATE * row["days_overdue"], 2))
    row["fine_paid"] = bool(row["fine_paid"])
    if row["status"] != "Returned":
        row["fine_amount"] = row["late_fee"]
    return row


def matches(row: dict, query: str) -> bool:
    """Accept substrings, identifiers and close spellings of names or words."""
    q = query.strip().casefold()
    for key in (("student_name","book_title","student_id","book_id") if "issue_id" in row else row):
        value = str(row[key] or "").casefold()
        if q in value or (len(q) >= 3 and any(
                SequenceMatcher(None, q, part).ratio() >= .74
                for part in [value, *value.split()])):
            return True
    return False


def select(rows: list[dict], f: Filters) -> list[dict]:
    """Sort after fuzzy matching and automatic status calculation."""
    if f.sort not in FIELDS or (f.start and f.end and f.start > f.end):
        raise HTTPException(422, "Invalid sort column or date range")
    result = [r for r in rows if (not f.status or r["status"] == f.status)
              and (not f.q or matches(r, f.q))]

    def key(r: dict) -> tuple:
        value = r[f.sort]
        return (value is not None, value.casefold() if isinstance(value, str) else value,
                r["issue_id"])

    return sorted(result, key=key, reverse=f.order == "desc")


def stats(rows: list[dict]) -> dict:
    """Aggregate the complete filtered set before pagination."""
    today = date.today()
    counts = Counter(r["status"] for r in rows)
    titles = {r["book_title"].casefold(): r["book_title"] for r in rows}
    freq = Counter(r["book_title"].casefold() for r in rows)
    daily = Counter(r["issue_date"] for r in rows)
    soon = sorted((r for r in rows if r["status"] == "Issued" and
                   0 <= (date.fromisoformat(r["due_date"]) - today).days <= 3),
                  key=lambda r: r["due_date"])
    peak = max(freq.values(), default=0)
    return dict(total=len(rows), counts={k: counts[k] for k in ("Issued","Returned","Overdue")},
                leaders=[titles[k] for k in freq if freq[k] == peak],
                top_titles=[dict(title=titles[k], loans=n) for k,n in freq.most_common(5)],
                daily=[dict(day=k, loans=daily[k]) for k in sorted(daily)],
                due_soon=soon, fees=round(sum(r["late_fee"] for r in rows), 2))


def export(rows: list[dict], fields=FIELDS) -> bytes:
    """Quote CSV cells and neutralize formula prefixes in user text."""
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(fields)
    for row in rows:
        writer.writerow("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                        else v for v in (row[k] for k in fields))
    return out.getvalue().encode("utf-8-sig")

CATALOG = {"books": ("book_id", "title"), "students": ("student_id", "name")}


def get_record(db: sqlite3.Connection, table: str, key: str) -> dict:
    """Identifiers come from the fixed catalog mapping, never request strings."""
    column, _ = CATALOG[table]
    row = db.execute(f"SELECT * FROM {table} WHERE {column}=?", (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No matching {table} record")
    return dict(row)


def catalog_write(db: sqlite3.Connection, item: Book | Student, key: str | None = None) -> dict:
    """Keep availability derived from the number currently checked out."""
    from database import audit
    table = "books" if isinstance(item, Book) else "students"
    column, label = CATALOG[table]
    data = item.model_dump()
    supplied = data.pop(column)
    if key and supplied and supplied != key:
        raise HTTPException(422, "The ID must match the URL")
    uid = key or supplied or uuid4().hex
    if key:
        get_record(db, table, key)
    if table == "books":
        used = db.execute("""SELECT count(*) FROM issues WHERE book_id=? AND
            status!='Returned' AND deleted_at IS NULL""",(uid,)).fetchone()[0]
        if used > data["total_copies"]:
            raise HTTPException(409,"Return outstanding copies before reducing stock")
        data["available_copies"] = data["total_copies"]-used
    try:
        if key:
            assignments = ",".join(f"{field}=?" for field in data)
            db.execute(f"UPDATE {table} SET {assignments} WHERE {column}=?", (*data.values(),uid))
        else:
            marks = ",".join("?" for _ in data)
            db.execute(f"INSERT INTO {table}({column},{','.join(data)}) VALUES(?,{marks})",
                       (uid,*data.values()))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409,"This ID or ISBN is already registered") from exc
    audit(db,table,uid,"update" if key else "create",label=data[label])
    return get_record(db,table,uid)


def catalog_delete(db: sqlite3.Connection, table: str, uid: str) -> None:
    from database import audit
    column, _ = CATALOG[table]
    get_record(db,table,uid)
    if db.execute(f"SELECT 1 FROM issues WHERE {column}=? LIMIT 1",(uid,)).fetchone():
        raise HTTPException(409,"Loan history references this record, including deleted loans")
    if db.execute(f"SELECT 1 FROM reservations WHERE {column}=? LIMIT 1",(uid,)).fetchone():
        raise HTTPException(409,"Cancel active reservations before removing this record.")
    db.execute(f"DELETE FROM {table} WHERE {column}=?",(uid,))
    audit(db,table,uid,"delete")


def link(db: sqlite3.Connection, data: dict, old: dict) -> None:
    """Resolve ID-first loans and preserve free-text compatibility."""
    for table, (column, label) in CATALOG.items():
        text = "book_title" if table=="books" else "student_name"
        uid, name = data[column], data[text]
        if uid:
            row = db.execute(f"SELECT * FROM {table} WHERE {column}=?", (uid,)).fetchone()
            if not row and not name:
                raise HTTPException(404,f"Unknown {column}")
        else:
            candidates = db.execute(f"SELECT * FROM {table} WHERE {label}=? COLLATE NOCASE LIMIT 2",
                                    (name,)).fetchall()
            if len(candidates)>1:
                raise HTTPException(409,"Several records match. Provide the exact ID.")
            row = candidates[0] if candidates else None
        if row is None:
            # Free-text legacy clients have no inventory field. Use an explicit initial estimate.
            item = (Book(book_id=uid,title=name,total_copies=3) if table=="books"
                    else Student(student_id=uid,name=name))
            row = catalog_write(db,item)
        if name and row[label].casefold()!=name.casefold() and old.get(column)!=uid:
            raise HTTPException(409,f"The supplied {text} does not match {column}")
        data[column] = row[column]
        if old and old.get(column)==uid and name and old[text]!=name and row[label].casefold()!=name.casefold():
            raise HTTPException(409,f"Change or clear {column} to select a different record")
        data[text] = row[label]


def active(row: dict) -> bool:
    return bool(row and not row.get("deleted_at") and row["status"]!="Returned")


def allocate(db: sqlite3.Connection, old: dict, new: dict) -> str | None:
    """Apply the difference in active loans in the caller's write transaction."""
    from database import audit
    previous = old["book_id"] if active(old) else None
    current = new["book_id"] if active(new) else None
    warning = None
    if current:
        others = db.execute("""SELECT b.title FROM issues i JOIN books b ON b.book_id=i.book_id
            WHERE i.student_id=? AND i.status!='Returned' AND i.deleted_at IS NULL AND i.issue_id!=?""",
            (new["student_id"],old.get("issue_id",-1))).fetchall()
        if len(others)>=MAX_LOANS and (not previous or old["student_id"]!=new["student_id"]):
            raise HTTPException(409,f"This student already has {MAX_LOANS} active loans")
        title = get_record(db,"books",current)["title"].casefold()
        if any(r[0].casefold()==title for r in others):
            warning = "This student already holds this title."
    if current and (previous != current or old.get("student_id") != new["student_id"]):
        # Preserve one available copy for each reader at the head of the queue.
        capacity = get_record(db,"books",current)["available_copies"] + int(previous == current)
        queue = db.execute("""SELECT reservation_id,student_id FROM reservations
                            WHERE book_id=? ORDER BY reservation_id""",(current,)).fetchall()
        eligible = {r["student_id"]: r["reservation_id"] for r in queue[:capacity]}
        if new["student_id"] in eligible:
            reservation = eligible[new["student_id"]]
            db.execute("DELETE FROM reservations WHERE reservation_id=?",(reservation,))
            audit(db,"reservations",reservation,"fulfilled",book_id=current,student_id=new["student_id"])
        elif queue and len(queue)>=capacity:
            raise HTTPException(409,"Copies are reserved for the next readers on the waitlist.")
    if previous != current:
        if previous:
            db.execute("UPDATE books SET available_copies=available_copies+1 WHERE book_id=?",(previous,))
            audit(db,"books",previous,"stock",delta=1)
        if current:
            result = db.execute("""UPDATE books SET available_copies=available_copies-1
                WHERE book_id=? AND available_copies>0""",(current,))
            if not result.rowcount:
                raise HTTPException(409,"No copies available. Return a copy before issuing this book.")
            audit(db,"books",current,"stock",delta=-1)
    return warning


def analytics(db: sqlite3.Connection, rows: list[dict]) -> dict:
    """Use actual return dates only. Report overdue percentage among active loans."""
    result = stats(rows)
    books = {r["book_id"]:dict(r) for r in db.execute("SELECT * FROM books")}
    students = {r["student_id"]:dict(r) for r in db.execute("SELECT * FROM students")}
    readers = Counter(r["student_id"] for r in rows)
    durations = [(date.fromisoformat(r["return_date"][:10])-date.fromisoformat(r["issue_date"])).days
                 for r in rows if r["return_date"]]
    active_count = sum(active(r) for r in rows)
    result.update(
        total_books=len(books), total_students=len(students),
        total_copies=sum(b["total_copies"] for b in books.values()),
        available_copies=sum(b["available_copies"] for b in books.values()),
        top_readers=[dict(student_id=k,name=students[k]["name"],loans=n) for k,n in readers.most_common(5)],
        genres=Counter(books[r["book_id"]]["category"] for r in rows),
        departments=Counter(students[r["student_id"]]["department"] for r in rows),
        overdue_rate=round(100*sum(active(r) and r["status"]=="Overdue" for r in rows)/active_count,2)
                     if active_count else 0,
        average_loan_duration=round(sum(durations)/len(durations),2) if durations else None,
        never_borrowed=[dict(r) for r in db.execute("""SELECT * FROM books b WHERE NOT EXISTS
            (SELECT 1 FROM issues i WHERE i.book_id=b.book_id)""")],
        fines_owed=round(sum(r["fine_amount"] for r in rows if not r["fine_paid"]),2))
    return result
