ALTER TABLE issues ADD COLUMN condition TEXT CHECK(condition IN ('Lost','Damaged'));
ALTER TABLE issues ADD COLUMN replacement_cost REAL NOT NULL DEFAULT 0 CHECK(replacement_cost >= 0);
CREATE TABLE IF NOT EXISTS reservations (
  reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
  book_id TEXT NOT NULL REFERENCES books(book_id),
  student_id TEXT NOT NULL REFERENCES students(student_id),
  created_at TEXT NOT NULL,
  UNIQUE (book_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_waitlist ON reservations(book_id, reservation_id);
PRAGMA user_version=4;
