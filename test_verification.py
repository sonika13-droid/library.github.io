"""Final integration checks using one isolated database per test."""
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

import api
import test_api
from database import SCHEMA
from services import DAYS, RATE


class VerificationTests(unittest.TestCase):
    setUp = test_api.LibraryTests.setUp

    def loan(self, **changes):
        body = dict(self.data, issue_date=str(date.today()))
        body.update(changes)
        return self.client.post("/issues", json=body).raise_for_status().json()

    def test_filtered_count_precedes_pagination(self):
        today = str(date.today())
        self.loan(student_name="Asha")
        self.loan(student_name="Tara")
        self.loan(student_name="Zoya", status="Returned")
        self.loan(student_name="Kavya", issue_date=str(date.today()-timedelta(days=1)))
        result = self.client.get("/issues", params=dict(
            start=today, end=today, status="Issued", sort="student_name",
            order="asc", limit=1, offset=1))
        self.assertEqual(result.headers["X-Total-Count"], "2")
        self.assertEqual([row["student_name"] for row in result.json()], ["Tara"])

    def test_catalog_filters_combine(self):
        for title, genre, copies in [("Dune","SF",1), ("Dune Messiah","SF",0), ("Dunes","Art",2)]:
            self.client.post("/books", json=dict(title=title, category=genre,
                                                 total_copies=copies)).raise_for_status()
        books = self.client.get("/books/search?q=Dune&category=sf&available_only=true").json()
        self.assertEqual([r["title"] for r in books], ["Dune"])

    def test_duplicate_isbn_import_is_atomic(self):
        data = b"title,isbn\nOne,978-0-553-29335-7\nTwo,9780553293357\n"
        for preview, code in [("true", 200), ("false", 422)]:
            r = self.client.post("/books/import?validate_only="+preview,
                                 files={"file":("sample.csv",data)})
            self.assertEqual(r.status_code, code)
            if code == 200:
                self.assertFalse(r.json()["valid"])
            self.assertEqual(self.client.get("/books").json(), [])
            self.assertEqual(self.client.get("/audit").json(), [])

    def test_query_limit_and_read_only_state(self):
        self.loan()
        self.loan()
        result = self.client.post("/admin/query", json={"sql":"SELECT * FROM issues", "limit":1})
        self.assertEqual(len(result.json()["rows"]), 1)
        for sql in ("SELECT 1; DELETE FROM issues", "UPDATE issues SET status='Returned'",
                    "PRAGMA table_info(issues)", "DROP TABLE issues", "INSERT INTO issues DEFAULT VALUES"):
            with self.subTest(sql=sql):
                self.assertEqual(self.client.post("/admin/query", json={"sql":sql}).status_code, 422)
        self.assertEqual(self.client.get("/stats").json()["counts"]["Issued"], 2)

    def test_waitlist_and_stock_roll_back_together(self):
        c = self.client
        c.post("/books", json=dict(title="Dune", book_id="B")).raise_for_status()
        self.loan(book_id="B", student_id="S1")
        c.post("/students", json=dict(name="Tara", student_id="S2")).raise_for_status()
        c.post("/reservations", json=dict(student_id="S2", book_id="B")).raise_for_status()
        c.delete("/issues/1").raise_for_status()
        self.assertEqual(c.post("/issues/1/restore").status_code, 409)
        self.assertTrue(c.get("/reservations").json()[0]["ready"])
        self.assertEqual(c.get("/books/B").json()["available_copies"], 1)
        self.assertEqual(c.get("/issues").json(), [])

    def test_bulk_return_rolls_back_on_damage(self):
        c = self.client
        first = self.loan()
        self.loan(student_name="Tara")
        c.post("/issues/2/condition", json=dict(condition="Damaged", replacement_cost=125)).raise_for_status()
        r = c.post("/bulk", json={"ids":[1,2], "action":"return"})
        self.assertEqual(r.status_code, 409)
        self.assertIsNone(c.get("/issues/1").json()["return_date"])
        self.assertEqual(c.get("/books/"+first["book_id"]).json()["available_copies"], 1)

    def test_v3_fixture_upgrades_and_restores(self):
        # Construct only a temporary pre-upgrade fixture. Exercise all operations via FastAPI.
        with closing(sqlite3.connect(api.DB)) as db, db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO books(book_id,title,total_copies,available_copies) VALUES('B','Dune',1,0)")
            db.execute("INSERT INTO students(student_id,name) VALUES('S','Asha')")
            db.execute("""INSERT INTO issues(student_name,book_title,student_id,book_id,
                issue_date,due_date,status) VALUES('Asha','Dune','S','B','2025-02-01','2025-02-15','Issued')""")
        backup = api.DB.read_bytes()
        c = self.client
        self.assertIsNone(c.get("/issues/1").json()["condition"])
        c.post("/issues/1/return").raise_for_status()
        c.post("/admin/restore", files={"file":("v3.db",backup)}).raise_for_status()
        self.assertEqual(c.get("/books/B").json()["available_copies"], 0)
        self.assertEqual(c.get("/issues/1").json()["replacement_cost"], 0)
        self.assertEqual(c.get("/reservations").json(), [])

    @patch("routers.extras.DEMO", True)
    def test_demo_walkthrough(self):
        self.client.post("/admin/seed?demo=true").raise_for_status()
        stats = self.client.get("/stats").json()
        self.assertEqual(len(stats["departments"]), 5)
        self.assertEqual(self.client.get("/books/BAD/history").status_code, 404)
        genres = {book["category"] for book in self.client.get("/books").json()}
        self.assertEqual(len(genres), 8)
        self.assertEqual(self.client.get("/books/DEMO-B001").json()["available_copies"], 0)
        self.assertEqual(stats["top_titles"][0], {"title":"Dune", "loans":10})
        if DAYS == 14 and RATE == 2:
            self.assertEqual(stats["fines_owed"], 144)
            self.assertEqual(len(stats["due_soon"]), 3)
