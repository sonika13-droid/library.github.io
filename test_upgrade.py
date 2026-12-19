"""Regression cases for the v2 routes and legacy migration."""
import sqlite3
import unittest
from datetime import date, timedelta
import api
import test_api
from services import DAYS, RATE


class UpgradeTests(unittest.TestCase):
    """Reuse the original per-test temporary database fixture."""
    setUp = test_api.LibraryTests.setUp

    def add(self, **changes) -> dict:
        data = dict(self.data, issue_date=str(date.today()))
        data.update(changes)
        return self.client.post("/issues", json=data).raise_for_status().json()

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["loan_days"], DAYS)

    def test_default_due(self):
        self.assertEqual(self.add()["due_date"], str(date.today()+timedelta(days=DAYS)))

    def test_automatic_fee(self):
        r = self.add(issue_date=str(date.today()-timedelta(days=DAYS+3)))
        self.assertEqual((r["status"],r["days_overdue"],r["late_fee"]),
                         ("Overdue",3,float(round(RATE*3,2))))

    def test_override(self):
        r = self.add(issue_date="2001-01-01",manual=True)
        self.assertEqual(r["status"], "Issued")
        self.assertEqual(r["late_fee"], 0)

    def test_due_today(self):
        self.add(due_date=str(date.today()))
        self.assertEqual(self.client.get("/stats").json()["due_soon"][0]["status"],"Issued")

    def test_page_header(self):
        for title in ["A","B","C"]:
            self.add(book_title=title)
        r = self.client.get("/issues?limit=1&offset=1&sort=book_title&order=asc")
        self.assertEqual(r.headers["X-Total-Count"], "3")
        self.assertEqual([v["book_title"] for v in r.json()], ["B"])

    def test_invalid_filters(self):
        for args in ("limit=0","offset=-1","sort=unknown","start=2025-02-01&end=2025-01-01"):
            self.assertEqual(self.client.get("/issues?"+args).status_code,422)

    def test_fuzzy_date(self):
        self.add(student_name="Ananya")
        self.add(student_name="Nikhil")
        r = self.client.get("/issues",params=dict(q="Anaya",start=str(date.today())))
        self.assertEqual(len(r.json()),1)

    def test_stats(self):
        self.add()
        self.add(book_title="DUNE", status="Returned")
        s = self.client.get("/stats").json()
        self.assertEqual(s["top_titles"][0]["loans"],2)
        self.assertEqual(s["counts"]["Returned"],1)
        self.assertEqual(s["daily"][0]["loans"],2)

    def test_export(self):
        self.add(book_title="=demo")
        self.add(book_title="Other",status="Returned")
        r = self.client.get("/issues/export?status=Issued")
        self.assertIn("'=demo", r.text)
        self.assertNotIn("Other", r.text)

    def test_mark_returned(self):
        self.add()
        r = self.client.post("/issues/1/return").json()
        self.assertTrue(r["return_date"])
        self.assertEqual(r["status"], "Returned")
        self.assertEqual(self.client.post("/issues/1/return").json(),r)

    def test_deleted_restore(self):
        self.add()
        self.client.delete("/issues/1")
        self.assertEqual(self.client.get("/issues/1").status_code,404)
        self.assertTrue(self.client.get("/issues?deleted=true").json()[0]["deleted_at"])
        self.assertIsNone(self.client.post("/issues/1/restore").json()["deleted_at"])
        self.assertEqual(self.client.get("/stats").json()["total"],1)

    def test_audit(self):
        self.add()
        self.client.put("/issues/1",json=self.data)
        self.client.delete("/issues/1")
        self.assertEqual([r["event"] for r in self.client.get("/activity").json()],
                         ["delete","update","create"])

    def test_bulk(self):
        self.add()
        self.add()
        for action in ("return","delete","restore"):
            r = self.client.post("/bulk",json=dict(action=action,ids=[1,2]))
            self.assertEqual(len(r.raise_for_status().json()),2)
        self.assertEqual(self.client.get("/stats").json()["counts"]["Returned"],2)

    def test_batch_rollback(self):
        self.add()
        r = self.client.post("/bulk",json=dict(action="delete",ids=[1,999]))
        self.assertEqual(r.status_code,404)
        self.assertEqual(self.client.get("/issues/1").status_code,200)

    def test_invalid_fields(self):
        for change in (dict(student_id="a!"),dict(book_id="x"*41),dict(due_date="2000-01-01")):
            self.assertEqual(self.client.post("/issues",json=dict(self.data,**change)).status_code,422)

    def test_legacy_update(self):
        self.add(student_id="ST-1",book_id="978-1")
        r = self.client.put("/issues/1",json=self.data).json()
        self.assertEqual((r["student_id"],r["book_id"]),("ST-1","978-1"))

    def test_migration(self):
        # Test fixture only. Runtime database access belongs exclusively to the API.
        db = sqlite3.connect(api.DB)
        try:
            db.execute("CREATE TABLE issues(issue_id INTEGER PRIMARY KEY, student_name TEXT, book_title TEXT, issue_date TEXT, status TEXT)")
            db.execute("INSERT INTO issues VALUES (7,'Asha','Dune','2020-01-01','Returned')")
            db.commit()
        finally:
            db.close()
        for _ in range(2):
            r = self.client.get("/issues/7").raise_for_status().json()
            self.assertEqual(r["due_date"],str(date(2020,1,1)+timedelta(days=DAYS)))
            self.assertEqual(r["status"],"Returned")
            self.assertIsNone(r["return_date"])
