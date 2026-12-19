"""Phase 3 tests use the temporary database fixture from the original suite."""
import unittest
from datetime import date
from unittest.mock import patch

import test_api


class ExtrasTests(unittest.TestCase):
    setUp = test_api.LibraryTests.setUp

    def prepare(self):
        self.client.post("/books", json=dict(title="Dune", book_id="B", total_copies=1)).raise_for_status()
        for name in ["A", "B", "C"]:
            self.client.post("/students", json=dict(name=name, student_id=name)).raise_for_status()
        self.loan = dict(student_id="A",book_id="B",status="Issued",issue_date=str(date.today()))
        self.client.post("/issues", json=self.loan).raise_for_status()

    @patch("routers.extras.DEMO", True)
    def test_seed_once(self):
        c = self.client
        self.assertEqual(c.post("/admin/seed").status_code,409)
        r = c.post("/admin/seed?demo=true").raise_for_status().json()
        self.assertTrue(r["created"])
        self.assertFalse(c.post("/admin/seed?demo=true").json()["created"])
        summary = c.get("/stats").json()
        self.assertEqual((summary["total_books"],summary["total_students"],summary["total"]),(44,20,68))
        self.assertEqual(summary["counts"],dict(Issued=12,Overdue=8,Returned=48))
        self.assertGreater(len(summary["due_soon"]),0)

    @patch("routers.extras.DEMO", False)
    def test_existing_library_protected(self):
        self.prepare()
        self.assertEqual(self.client.post("/admin/seed").status_code,409)
        self.assertEqual(len(self.client.get("/books").json()),1)

    def test_waitlist_order(self):
        self.prepare()
        c = self.client
        for reader in ["B","C"]:
            c.post("/reservations", json=dict(book_id="B",student_id=reader)).raise_for_status()
        self.assertEqual(c.post("/reservations", json=dict(book_id="B",student_id="C")).status_code,409)
        self.assertEqual(c.post("/issues/1/renew").status_code,409)
        c.post("/issues/1/return").raise_for_status()
        self.assertTrue(c.get("/reservations?student_id=B").json()[0]["ready"])
        self.assertEqual(c.post("/issues",json=dict(self.loan,student_id="C")).status_code,409)
        c.post("/issues",json=dict(self.loan,student_id="B")).raise_for_status()
        pending = c.get("/reservations").json()
        self.assertEqual([r["student_id"] for r in pending],["C"])
        c.delete("/reservations/"+str(pending[0]["reservation_id"])).raise_for_status()
        self.assertEqual(c.get("/reservations").json(),[])

    def test_condition_guard_and_recovery(self):
        self.prepare()
        c = self.client
        path = "/issues/1/condition"
        for kind in ["Lost","Damaged"]:
            r = c.post(path,json=dict(condition=kind,replacement_cost=450)).raise_for_status().json()
            self.assertEqual(r["replacement_cost"],450)
            self.assertEqual(r["condition"],kind)
            self.assertEqual(c.post("/issues/1/return").status_code,409)
            self.assertEqual(c.delete("/issues/1").status_code,409)
            self.assertEqual(c.get("/books/B").json()["available_copies"],0)
        c.post(path,json=dict(condition="Recovered")).raise_for_status()
        c.post("/issues/1/return").raise_for_status()
        self.assertEqual(c.get("/books/B").json()["available_copies"],1)

    def test_snapshot_contains_extras(self):
        self.prepare()
        c = self.client
        c.post("/issues/1/condition",json=dict(condition="Damaged",replacement_cost=100)).raise_for_status()
        c.post("/reservations",json=dict(book_id="B",student_id="B")).raise_for_status()
        data = c.get("/admin/backup").raise_for_status().content
        c.delete("/reservations/1").raise_for_status()
        c.post("/admin/restore",files={"file":("test.db",data)}).raise_for_status()
        self.assertEqual(len(c.get("/reservations").json()),1)
        self.assertEqual(c.get("/issues/1").json()["condition"],"Damaged")
