"""Validation shared by issue and batch routes."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

Status = Literal["Issued", "Returned", "Overdue"]
IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,39}$"


class Issue(BaseModel):
    """Legacy four-field payloads remain valid."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    student_name: str | None = Field(None, min_length=1, max_length=100)
    book_title: str | None = Field(None, min_length=1, max_length=200)
    issue_date: date
    status: Status
    student_id: str | None = Field(None, pattern=IDENTIFIER)
    book_id: str | None = Field(None, pattern=IDENTIFIER)
    due_date: date | None = None
    manual: bool = False
    fine_paid: bool = False

    @model_validator(mode="after")
    def dates(self) -> "Issue":
        """Reject impossible loan periods."""
        if not (self.student_name or self.student_id) or not (self.book_title or self.book_id):
            raise ValueError("Provide a student and a book by ID or name")
        if self.issue_date > date.today():
            raise ValueError("Issue date cannot be in the future")
        if self.due_date and self.due_date < self.issue_date:
            raise ValueError("Due date cannot precede issue date")
        return self


class Batch(BaseModel):
    """Apply one action to a page of selected loans."""
    action: Literal["return", "delete", "restore"]
    ids: list[int] = Field(min_length=1, max_length=100)

class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Book(Record):
    book_id: str | None = Field(None, pattern=IDENTIFIER)
    title: str = Field(min_length=1, max_length=200)
    author: str = Field("", max_length=150)
    isbn: str | None = Field(None, pattern=r"^([0-9]{9}[0-9X]|[0-9]{13})$")
    category: str = Field("Unclassified", min_length=1, max_length=100)
    publisher: str = Field("", max_length=150)
    year: int | None = Field(None, ge=1, le=9999)
    total_copies: int = Field(1, ge=0, le=1000000)

    @field_validator("isbn", mode="before")
    @classmethod
    def normalize(cls, value):
        if isinstance(value,str):
            return value.replace("-", "").replace(" ", "").upper() or None
        return value


class Student(Record):
    student_id: str | None = Field(None, pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=100)
    department: str = Field("Unassigned", min_length=1, max_length=100)
    year: int | None = Field(None, ge=1, le=12)
    email: str | None = Field(None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = Field(None, pattern=r"^\+?[0-9][0-9 ()-]{5,18}[0-9]$")


class Console(Record):
    sql: str = Field(min_length=1, max_length=8000)
    limit: int = Field(100, ge=1, le=500)
