import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
import api


class LibraryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        original = api.DB
        self.addCleanup(setattr, api, "DB", original)
        api.DB = Path(folder.name) / "library.db"
        self.client = TestClient(api.app)
        self.data = dict(student_name=" Mira ", book_title="Dune",
                         issue_date="2026-01-01", status="Issued")

    def test_lifecycle(self):
        c = self.client
        self.assertEqual(c.get("/issues").json(), [])
        result = c.post("/issues", json=self.data)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["student_name"], "Mira")
        for status in ("Overdue", "Returned"):
            result = c.put("/issues/1", json=dict(self.data, status=status))
            self.assertEqual(result.status_code, 200)
            self.assertEqual(c.get("/issues/1").json()["status"], status)
        self.assertEqual(c.delete("/issues/1").status_code, 204)
        self.assertEqual(c.get("/issues").json(), [])

    def test_missing(self):
        for method in ("GET", "PUT", "DELETE"):
            self.assertEqual(self.client.request(method, "/issues/99", json=self.data).status_code, 404)

    def test_validation(self):
        for key, value in [("student_name", " "), ("book_title", ""),
                           ("issue_date", "2026-02-30"), ("issue_date", "2999-01-01"),
                           ("status", "Lost")]:
            with self.subTest(key=key, value=value):
                self.assertEqual(self.client.post("/issues", json={**self.data, key:value}).status_code, 422)
        self.assertEqual(self.client.get("/issues").json(), [])

    def test_repeat_title(self):
        for name in ("O'Neil", "Asha"):
            self.client.post("/issues", json=dict(self.data, student_name=name))
        self.assertEqual([r["student_name"] for r in self.client.get("/issues").json()], ["Asha", "O'Neil"])
