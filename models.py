"""Validation shared by issue and batch routes."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal["Issued", "Returned", "Overdue"]
IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,39}$"


class Issue(BaseModel):
    """Legacy four-field payloads remain valid."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    student_name: str = Field(min_length=1, max_length=100)
    book_title: str = Field(min_length=1, max_length=200)
    issue_date: date
    status: Status
    student_id: str | None = Field(None, pattern=IDENTIFIER)
    book_id: str | None = Field(None, pattern=IDENTIFIER)
    due_date: date | None = None
    manual: bool = False

    @model_validator(mode="after")
    def dates(self) -> "Issue":
        """Reject impossible loan periods."""
        if self.issue_date > date.today():
            raise ValueError("Issue date cannot be in the future")
        if self.due_date and self.due_date < self.issue_date:
            raise ValueError("Due date cannot precede issue date")
        return self


class Batch(BaseModel):
    """Apply one action to a page of selected loans."""
    action: Literal["return", "delete", "restore"]
    ids: list[int] = Field(min_length=1, max_length=100)
