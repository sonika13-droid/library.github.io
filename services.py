"""Calendar rules, filtering, summaries and safe spreadsheet export."""
import csv
import io
import os
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field
from models import Status

DAYS = int(os.getenv("LOAN_DAYS", "14"))
RATE = Decimal(os.getenv("DAILY_FEE", "2.00"))
if not 1 <= DAYS <= 3650 or not RATE.is_finite() or not 0 <= RATE <= 100000:
    raise ValueError("Check LOAN_DAYS (1–3650) and DAILY_FEE (0–100000)")

FIELDS = ("issue_id", "student_name", "student_id", "book_title", "book_id",
          "issue_date", "due_date", "status", "days_overdue", "late_fee",
          "return_date", "deleted_at", "manual")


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
    return row


def matches(row: dict, query: str) -> bool:
    """Accept substrings, identifiers and close spellings of names or words."""
    q = query.strip().casefold()
    for key in ("student_name", "book_title", "student_id", "book_id"):
        value = (row[key] or "").casefold()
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


def export(rows: list[dict]) -> bytes:
    """Quote CSV cells and neutralize formula prefixes in user text."""
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(FIELDS)
    for row in rows:
        writer.writerow("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                        else v for v in (row[k] for k in FIELDS))
    return out.getvalue().encode("utf-8-sig")
