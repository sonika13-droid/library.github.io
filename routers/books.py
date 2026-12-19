"""Catalog CRUD, fuzzy search, loan history and transactional CSV import."""
import csv
import io
from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import ValidationError
from database import session
from models import Book
from services import catalog_write, catalog_delete, get_record, matches, enrich

router = APIRouter(prefix="/books", tags=["Books"])


@router.get("")
@router.get("/search")
def books(q: str = Query("",max_length=200), category: str = "", available_only: bool = False) -> list:
    with session() as db:
        rows = db.execute("""SELECT * FROM books WHERE (?='' OR category=? COLLATE NOCASE)
            AND (?=0 OR available_copies>0) ORDER BY title""",(category,category,available_only))
        return [dict(r) for r in rows if matches(dict(r),q)]


@router.post("",status_code=201)
def create(book: Book) -> dict:
    with session(True) as db:
        return catalog_write(db,book)


@router.post("/import")
def import_csv(file: UploadFile, validate_only: bool = True) -> dict:
    """Validate all rows, including conflicts inside the file. Preview rolls back."""
    raw = file.file.read(5_000_001)
    if len(raw)>5_000_000:
        raise HTTPException(422,"CSV exceeds 5 MB")
    errors, preview = [], []
    with session(True) as db:
        try:
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True)
            headers = reader.fieldnames or []
            if "title" not in headers or len(headers)!=len(set(headers)) or set(headers)-Book.model_fields.keys():
                raise HTTPException(422,"Use a title column and unique book input fields only")
            for i, row in enumerate(reader,2):
                if i>5001:
                    raise HTTPException(422,"Upload at most 5000 books")
                try:
                    if None in row or None in row.values():
                        raise HTTPException(422,"Wrong number of columns")
                    item = Book.model_validate({k:v for k,v in row.items() if v.strip()})
                    preview.append(catalog_write(db,item))
                except (ValidationError,HTTPException) as exc:
                    message = exc.detail if isinstance(exc,HTTPException) else str(exc)
                    errors.append(dict(line=i,message=message))
        except (UnicodeError,csv.Error) as exc:
            raise HTTPException(422,"Upload valid UTF-8 CSV") from exc
        if not errors and not preview:
            raise HTTPException(422,"CSV contains no books")
        if validate_only or errors:
            db.rollback()
        if errors and not validate_only:
            raise HTTPException(422,dict(message="No books imported",errors=errors))
        return dict(valid=not errors,errors=errors,preview=preview[:20],
                    validated=len(preview),imported=0 if validate_only else len(preview))


@router.get("/{book_id:path}/history")
def history(book_id: str) -> list:
    with session() as db:
        get_record(db,"books",book_id)
        return [enrich(dict(r)) for r in db.execute(
            "SELECT * FROM issues WHERE book_id=? ORDER BY issue_id DESC",(book_id,))]


@router.get("/{book_id:path}")
def read(book_id: str) -> dict:
    with session() as db:
        return get_record(db,"books",book_id)


@router.put("/{book_id:path}")
def update(book_id: str, book: Book) -> dict:
    with session(True) as db:
        return catalog_write(db,book,book_id)


@router.delete("/{book_id:path}",status_code=204)
def delete(book_id: str) -> None:
    with session(True) as db:
        catalog_delete(db,"books",book_id)
