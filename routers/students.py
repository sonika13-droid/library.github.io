"""Student records and borrowing history."""
from fastapi import APIRouter, Query
from database import session
from models import Student
from services import catalog_write, catalog_delete, get_record, matches, enrich

router = APIRouter(prefix="/students",tags=["Students"])


@router.get("")
def students(q: str = Query("",max_length=200)) -> list:
    with session() as db:
        return [dict(r) for r in db.execute("SELECT * FROM students ORDER BY name")
                if matches(dict(r),q)]


@router.post("",status_code=201)
def create(student: Student) -> dict:
    with session(True) as db:
        return catalog_write(db,student)


@router.get("/{student_id:path}/loans")
def loans(student_id: str) -> list:
    with session() as db:
        get_record(db,"students",student_id)
        return [enrich(dict(r)) for r in db.execute(
            "SELECT * FROM issues WHERE student_id=? ORDER BY issue_id DESC",(student_id,))]


@router.get("/{student_id:path}")
def read(student_id: str) -> dict:
    with session() as db:
        return get_record(db,"students",student_id)


@router.put("/{student_id:path}")
def update(student_id: str, student: Student) -> dict:
    with session(True) as db:
        return catalog_write(db,student,student_id)


@router.delete("/{student_id:path}",status_code=204)
def delete(student_id: str) -> None:
    with session(True) as db:
        catalog_delete(db,"students",student_id)
