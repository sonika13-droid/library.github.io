import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

DB = Path(__file__).with_name("library.db")
app = FastAPI(title="Library Book Issue Tracker")


class Issue(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    student_name: str = Field(min_length=1, max_length=100)
    book_title: str = Field(min_length=1, max_length=200)
    issue_date: date
    status: Literal["Issued", "Returned", "Overdue"]

    @field_validator("issue_date")
    @classmethod
    def check_date(cls, value):
        if value > date.today():
            raise ValueError("Issue date cannot be in the future")
        return value


def execute(sql, params=()):
    with closing(sqlite3.connect(DB)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS issues (
            issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL CHECK(length(trim(student_name)) > 0),
            book_title TEXT NOT NULL CHECK(length(trim(book_title)) > 0),
            issue_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('Issued','Returned','Overdue'))
        )""")
        return [dict(row) for row in db.execute(sql, params)]


def single(rows):
    if not rows:
        raise HTTPException(404, "Issue not found")
    return rows[0]


@app.get("/issues")
def records():
    return execute("SELECT * FROM issues ORDER BY issue_date DESC, issue_id DESC")


@app.get("/issues/{issue_id}")
def read(issue_id: int):
    return single(execute("SELECT * FROM issues WHERE issue_id=?", (issue_id,)))


@app.post("/issues", status_code=201)
def create(issue: Issue):
    return single(execute("""INSERT INTO issues(student_name,book_title,issue_date,status)
        VALUES (:student_name,:book_title,:issue_date,:status) RETURNING *""",
        issue.model_dump(mode="json")))


@app.put("/issues/{issue_id}")
def update(issue_id: int, issue: Issue):
    return single(execute("""UPDATE issues SET student_name=:student_name,
        book_title=:book_title, issue_date=:issue_date, status=:status
        WHERE issue_id=:id RETURNING *""", dict(issue.model_dump(mode="json"), id=issue_id)))


@app.delete("/issues/{issue_id}", status_code=204)
def delete(issue_id: int):
    single(execute("DELETE FROM issues WHERE issue_id=? RETURNING issue_id", (issue_id,)))
