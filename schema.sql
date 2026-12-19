PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE books (
  book_id TEXT PRIMARY KEY NOT NULL,
  title TEXT NOT NULL CHECK(length(trim(title)) > 0),
  author TEXT NOT NULL DEFAULT '',
  isbn TEXT UNIQUE,
  category TEXT NOT NULL DEFAULT 'Unclassified',
  publisher TEXT NOT NULL DEFAULT '',
  year INTEGER CHECK(year BETWEEN 1 AND 9999),
  total_copies INTEGER NOT NULL CHECK(total_copies >= 0),
  available_copies INTEGER NOT NULL CHECK(available_copies BETWEEN 0 AND total_copies)
);
CREATE TABLE students (
  student_id TEXT PRIMARY KEY NOT NULL,
  name TEXT NOT NULL CHECK(length(trim(name)) > 0),
  department TEXT NOT NULL DEFAULT 'Unassigned',
  year INTEGER CHECK(year BETWEEN 1 AND 12),
  email TEXT,
  phone TEXT
);
CREATE TABLE issues (
  issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_name TEXT NOT NULL CHECK(length(trim(student_name)) > 0),
  book_title TEXT NOT NULL CHECK(length(trim(book_title)) > 0),
  student_id TEXT NOT NULL REFERENCES students(student_id),
  book_id TEXT NOT NULL REFERENCES books(book_id),
  issue_date TEXT NOT NULL,
  due_date TEXT NOT NULL CHECK(due_date >= issue_date),
  status TEXT NOT NULL CHECK(status IN ('Issued','Returned','Overdue')),
  manual INTEGER NOT NULL DEFAULT 0 CHECK(manual IN (0,1)),
  return_date TEXT,
  renewal_count INTEGER NOT NULL DEFAULT 0 CHECK(renewal_count BETWEEN 0 AND 2),
  fine_amount REAL NOT NULL DEFAULT 0 CHECK(fine_amount >= 0),
  fine_paid INTEGER NOT NULL DEFAULT 0 CHECK(fine_paid IN (0,1)),
  deleted_at TEXT
);
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  action TEXT NOT NULL,
  details TEXT NOT NULL,
  timestamp TEXT NOT NULL
);
CREATE INDEX idx_student_name ON issues(student_name);
CREATE INDEX idx_book_title ON issues(book_title);
CREATE INDEX idx_status ON issues(status);
CREATE INDEX idx_book_id ON issues(book_id);
CREATE INDEX idx_student_id ON issues(student_id);
CREATE INDEX idx_category ON books(category);
PRAGMA user_version=3;
