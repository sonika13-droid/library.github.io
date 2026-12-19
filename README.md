# Library Book Issue Tracker

A local register for college librarians to track who borrowed a book, when it was issued and whether it has been returned.

**[Open the tracker](http://127.0.0.1:8501)** · **[Explore the API](http://127.0.0.1:8000/docs)**

Both links work after you start the services below. The GitHub Pages website in this repository is separate from the Python application.

## What you can do

- **Add a loan** with a student name, book title, issue date and status.
- **Find a record** by student or title, then filter by status.
- **Update a loan** to record a return, mark it overdue or correct a mistake.
- **Review circulation** using the total, most issued titles and counts for Issued, Returned and Overdue.
- **Delete an incorrect entry** after reviewing the student and title in the confirmation dialog.

## Run locally on Windows

Use PowerShell with Git and Python 3.13 installed. The application uses Python's built-in SQLite library and requires SQLite 3.35 or newer.

### 1. Set up the project once

If you already have the repository, open PowerShell in its root folder and skip the first two commands. If the virtual environment and dependencies are ready, go straight to step 2.

```powershell
git clone https://github.com/sonika13-droid/library.github.io.git
Set-Location library.github.io
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Start FastAPI in terminal 1

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Keep this terminal open. Visit [the issue list](http://127.0.0.1:8000/issues) to check the connection. A new database returns `[]`.

### 3. Start Streamlit in terminal 2

Open a second PowerShell window in the same repository folder.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501). To stop the application, press **Ctrl+C** in each terminal. For later sessions, repeat steps 2 and 3.

## Try a three-loan demonstration

In an empty register, select **Add record**, enter each loan with a valid issue date and choose **Save record**.

| Student | Book title | Initial status |
| --- | --- | --- |
| Asha | Dune | Issued |
| Mira | The Hobbit | Overdue |
| Ravi | Dune | Issued |

Under **Manage record**, select Asha's loan, choose **Edit**, change its status to **Returned** and save.

You should see **3 total issues**, **1 Issued**, **1 Returned** and **1 Overdue**. **Dune** leads with two issues. Filter by Overdue to see only Mira's loan. The dashboard still summarizes the entire register.

### How the counts work

- Each saved loan counts once, including returned loans. Use **Edit** for returns because **Delete** removes the loan from the history and totals.
- The librarian marks overdue loans manually. The application stores the issue date and has no automatic due-date calculation.
- Title matching ignores capitalization. If several titles share the highest count, the dashboard lists all of them.

## Architecture

`Streamlit (app.py) → HTTPX → FastAPI (api.py) → SQLite (library.db)`

Streamlit displays the register and calculates summaries from the API response. FastAPI handles validation and all database operations. It creates `library.db` and the `issues` table on first database access.

| Column | SQLite type | Rule |
| --- | --- | --- |
| `issue_id` | INTEGER | Automatically generated primary key |
| `student_name` | TEXT | Required, up to 100 characters |
| `book_title` | TEXT | Required, up to 200 characters |
| `issue_date` | TEXT | Valid date in YYYY-MM-DD format, today or earlier |
| `status` | TEXT | Issued, Returned or Overdue |

The API trims surrounding spaces and rejects blank names and titles. Each loan has its own ID, even when a student borrows the same title again.

## REST API

Use [Swagger UI](http://127.0.0.1:8000/docs) to try requests against your local database.

| Method | Path | Action | Success |
| --- | --- | --- | --- |
| GET | `/issues` | List loans, newest issue date first | 200 |
| GET | `/issues/{issue_id}` | Read one loan | 200 |
| POST | `/issues` | Create a loan | 201 |
| PUT | `/issues/{issue_id}` | Replace all four editable fields | 200 |
| DELETE | `/issues/{issue_id}` | Permanently remove a loan | 204 |

Example request body for POST or PUT

```json
{
  "student_name": "Asha",
  "book_title": "Dune",
  "issue_date": "2026-11-01",
  "status": "Returned"
}
```

A missing record returns **404**. Invalid input returns **422**. Changes made through Swagger UI affect the same register used by Streamlit.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The four tests in `test_api.py` cover the loan lifecycle, missing IDs, invalid input and repeated titles. They use temporary databases and can run with both services stopped.

## Troubleshooting and data care

| Symptom | What to check |
| --- | --- |
| The tracker shows a request error | Open [the issue list](http://127.0.0.1:8000/issues). If it fails, start FastAPI on port 8000 and refresh Streamlit. |
| Python reports a missing module | Install `requirements.txt` using the virtual environment command in step 1. |
| A port is already in use | Check whether the corresponding local link already works before starting another instance. |
| A loan appears to be missing | Clear the search field and set **Filter by status** to **All**. |

Keep both services on localhost because the application has no login or access controls. Git ignores the database. To back up records, stop FastAPI and copy `library.db` to a private location before restarting.

## AI-assisted development log

OpenAI Codex helped translate the assessment into a database schema, REST endpoints, Streamlit forms and automated tests. The original request included “Library Book Issue Tracker” and “use sqllite finish the report and the project”. The course instructions required API-only database access and full CRUD support.

| Issue observed | Resolution | Verification |
| --- | --- | --- |
| The first test run could not import FastAPI while installation was incomplete. | Install the runtime dependencies separately in the virtual environment. | All four API tests passed. |
| The first browser capture showed the counters before the register finished loading. | Allow more time for the interface to render and repeat the demonstration. | The register, record controls and add form appeared with the expected totals. |
