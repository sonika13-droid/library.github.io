"""Phase 1 integration checks. No live services or production files required."""
import unittest
from datetime import date, timedelta
import test_api
from services import MAX_LOANS, DAYS, RATE


class FoundationTests(unittest.TestCase):
    setUp = test_api.LibraryTests.setUp

    def catalog(self, stock=1):
        self.book = dict(book_id="B1", title="Foundation", category="Science fiction",
                         isbn="978-0-553-29335-7", total_copies=stock)
        self.student = dict(student_id="S1",name="Asha Rao",department="CSE")
        self.client.post("/books",json=self.book).raise_for_status()
        self.client.post("/students",json=self.student).raise_for_status()
        self.loan = dict(student_id="S1",book_id="B1",status="Issued",issue_date=str(date.today()))

    def test_catalog(self):
        self.catalog()
        c = self.client
        self.assertEqual(c.post("/books",json=dict(self.book,book_id="B2")).status_code,409)
        self.assertEqual(len(c.get("/books/search?q=Foundaton&available_only=true").json()),1)
        self.assertEqual(c.put("/books/B1",json=dict(self.book,year=1951)).json()["year"],1951)
        self.assertEqual(c.put("/students/S1",json=dict(self.student,year=2)).json()["year"],2)
        self.assertEqual(c.delete("/students/S1").status_code,204)
        self.assertEqual(c.delete("/books/B1").status_code,204)
        self.assertEqual(c.get("/books/B1").status_code,404)

    def test_inventory(self):
        self.catalog()
        c = self.client
        c.post("/issues",json=self.loan).raise_for_status()
        self.assertEqual(c.post("/issues",json=self.loan).status_code,409)
        self.assertEqual(c.get("/books/search?available_only=true").json(),[])
        self.assertEqual(c.delete("/books/B1").status_code,409)
        c.delete("/issues/1").raise_for_status()
        c.post("/issues",json=self.loan).raise_for_status()
        self.assertEqual(c.post("/issues/1/restore").status_code,409)
        c.post("/issues/2/return").raise_for_status()
        c.post("/issues/1/restore").raise_for_status()
        self.assertEqual(c.get("/books/B1").json()["available_copies"],0)

    def test_limits(self):
        self.catalog(MAX_LOANS+1)
        for i in range(MAX_LOANS):
            loan = self.client.post("/issues",json=self.loan).raise_for_status().json()
            if i:
                self.assertIn("warning",loan)
        self.assertEqual(self.client.post("/issues",json=self.loan).status_code,409)

    def test_renew(self):
        self.catalog()
        self.client.post("/issues",json=self.loan).raise_for_status()
        for n in (1,2):
            r = self.client.post("/issues/1/renew").raise_for_status().json()
            self.assertEqual(r["renewal_count"],n)
            self.assertEqual(r["due_date"],str(date.today()+timedelta(days=(n+1)*DAYS)))
        self.assertEqual(self.client.post("/issues/1/renew").status_code,409)

    def test_fines(self):
        self.catalog()
        self.loan["issue_date"] = str(date.today()-timedelta(days=DAYS+4))
        self.client.post("/issues",json=self.loan).raise_for_status()
        r = self.client.post("/issues/1/return").raise_for_status().json()
        self.assertEqual(r["fine_amount"],float(round(4*RATE,2)))
        self.client.put("/issues/1",json=dict(self.loan,status="Returned",fine_paid=True)).raise_for_status()
        self.assertEqual(self.client.get("/stats").json()["fines_owed"],0)

    def test_statistics(self):
        self.catalog()
        c = self.client
        self.assertEqual(len(c.get("/stats").json()["never_borrowed"]),1)
        c.post("/issues",json=self.loan).raise_for_status()
        self.assertEqual(len(c.get("/books/B1/history").json()),1)
        self.assertEqual(len(c.get("/students/S1/loans").json()),1)
        self.assertEqual(c.get("/search?q=Asha").json()["issues"][0]["book_id"],"B1")
        s = c.get("/stats").json()
        self.assertEqual(s["departments"],{"CSE":1})
        self.assertEqual(s["genres"],{"Science fiction":1})
        self.assertEqual(s["top_readers"][0]["student_id"],"S1")

    def test_import(self):
        c = self.client
        files = {"file":("books.csv",b"title,total_copies\nDune,3\n")}
        self.assertTrue(c.post("/books/import",files=files).json()["valid"])
        self.assertEqual(c.get("/books").json(),[])
        bad = {"file":("books.csv",b"title,total_copies\nDune,3\nOther,-1\n")}
        self.assertFalse(c.post("/books/import",files=bad).json()["valid"])
        self.assertEqual(c.post("/books/import?validate_only=false",files=bad).status_code,422)
        self.assertEqual(c.get("/audit").json(),[])
        self.assertEqual(c.post("/books/import?validate_only=false",files=files).json()["imported"],1)

    def test_explorer(self):
        self.catalog()
        c = self.client
        self.assertEqual({r["name"] for r in c.get("/admin/tables").json()},
                         {"issues", "books", "students", "audit_log", "reservations"})
        self.assertEqual(c.get("/admin/table/books").headers["X-Total-Count"],"1")
        self.assertEqual(c.get("/admin/table/unknown").status_code,404)
        self.assertIn("Foundation",c.get("/export/books.csv").text)
        self.assertEqual(len(c.get("/audit").json()),2)

    def test_query(self):
        self.catalog()
        for sql in ("INSERT INTO books DEFAULT VALUES","DELETE FROM books","UPDATE books SET title='x'",
                    "DROP TABLE books","SELECT 1; SELECT 2","PRAGMA user_version","ATTACH 'x' AS y",
                    "ALTER TABLE books ADD COLUMN x","SELECT * FROM pragma_table_info('books')"):
            with self.subTest(sql=sql):
                self.assertEqual(self.client.post("/admin/query",json={"sql":sql}).status_code,422)
        r = self.client.post("/admin/query",json=dict(sql="SELECT title FROM books",limit=1))
        self.assertEqual(r.json()["rows"],[["Foundation"]])

    def test_backup(self):
        self.catalog()
        c = self.client
        c.post("/issues",json=self.loan).raise_for_status()
        snapshot = c.get("/admin/backup").raise_for_status().content
        c.post("/issues/1/return").raise_for_status()
        self.assertEqual(c.post("/admin/restore",files={"file":("bad.db",b"invalid")}).status_code,422)
        self.assertEqual(c.get("/books/B1").json()["available_copies"],1)
        c.post("/admin/restore",files={"file":("backup.db",snapshot)}).raise_for_status()
        self.assertEqual(c.get("/books/B1").json()["available_copies"],0)
        self.assertEqual(c.get("/issues/1").json()["status"],"Issued")
