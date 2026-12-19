# Library Book Issue Tracker

A local circulation desk for issuing books, checking deadlines and recording returns. Search a student's loans, see what is due next and export a filtered register. The existing GitHub Pages website remains separate.

[Dashboard](http://127.0.0.1:8501) · [API documentation](http://127.0.0.1:8000/docs) · [Health](http://127.0.0.1:8000/health) · [Test checklist](CHECKLIST.md)

## Run on Windows

Use Python 3.13 with SQLite 3.35 or newer, Git and PowerShell 7. Clone once if you don't already have the project.

```powershell
git clone https://github.com/sonika13-droid/library.github.io.git
Set-Location library.github.io
```

From the repository folder, start both services with one command.

```powershell
.\run.ps1
```

The launcher prepares .venv, installs requirements, checks ports 8000 and 8501, starts both services on 127.0.0.1 and opens the dashboard. Leave that terminal open. Press Ctrl+C there to stop. If a port is busy, check for an existing instance first.

### Manual fallback

If your shell blocks scripts, keep its policy unchanged. Run these commands in one terminal.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open another terminal in the same folder and start Streamlit.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open [the dashboard](http://127.0.0.1:8501). Use Ctrl+C in each terminal to stop.

### Optional demo

In a second terminal with the API running, add 40 synthetic loans to an empty register.

```powershell
.\.venv\Scripts\python.exe seed.py
```

The script checks active and deleted records before writing. Use `--append` only if you intend to mix in additional sample data. Refresh after 12 seconds. For a clean demonstration use a separate clone with no live services running.

## Using the desk

| Tab | What you can do |
| --- | --- |
| Dashboard | Compare total, issued, returned and overdue counts. See leading titles including ties, books due today through the next three days, a status donut and the five most issued titles. |
| Register | Search names, titles or IDs, filter by status and issue date, sort by any field and page through results. Open a loan to edit or return it. Select rows on one page to return or soft-delete together. Restore from Recently deleted. |
| Add Loan | Enter student and book names, optional identifiers, issue date and due date. Use Automatic or choose an explicit status. |
| Insights | Review loans by issue date, estimated fees and the UTC activity log. Download a printable HTML summary, open it locally and select Print or Save as PDF. |

Sidebar filters apply to the charts, totals and exports. Activity covers all loans. CSV includes every matching row across pages. Returned loans still count toward total circulation. Deleted loans leave active totals until restored. The Streamlit menu lets you switch between light and dark themes.

## Screenshots

Captured in a temporary register with 43 synthetic loans. Your counts will reflect your own records.

![Dashboard showing issue totals, due dates and charts](screenshots/dashboard.png)

[Register](screenshots/register.png) · [Add Loan](screenshots/add.png) · [Insights](screenshots/insights.png)

## Lending policy

The default loan period is 14 calendar days. Each overdue day costs an estimated ₹2.00. To change either setting, set environment variables in the launch terminal before starting the API.

```powershell
$env:LOAN_DAYS = "21"
$env:DAILY_FEE = "1.50"
.\run.ps1
```

The period applies to new default due dates and missing dates during migration. Existing due dates stay fixed. An automatic loan becomes overdue the day after its deadline, based on the API computer's calendar. Explicit Issued suppresses automatic detection. Explicit Overdue flags a loan even before its deadline, with zero fee until it is late. Returning a loan records UTC time and removes its active fee estimate. The app does not collect payments.

IDs accept 1–40 characters beginning with an ASCII letter or digit, followed by letters, digits, dots, underscores, slashes or hyphens. Book ID accepts an ISBN as an identifier without verifying its checksum.

## Architecture and storage

`Streamlit → HTTPX → FastAPI → SQLite`

- `app.py`, `style.css` and `.streamlit/config.toml` define the four views and visual theme.
- `api_client.py` handles loopback requests, retry messages and a 12-second read cache cleared on UI writes.
- `api.py` mounts `routers/issues.py`. Validation lives in `models.py`, circulation rules and CSV generation in `services.py`, transactions and migration in `database.py`.
- FastAPI creates `library.db` on first use. The original fields are issue_id, student_name, book_title, issue_date and status. Migration adds student_id, book_id, due_date, return_date, deleted_at and manual. Legacy returns with unknown timestamps stay blank.
- SQLite uses WAL, indexes on student_name, book_title and status, and an activity table. User values are bound parameters. Bulk changes and audit events commit together.
- This is a local, single-desk application without authentication. Keep it on loopback. Stop services before backing up the database and any accompanying WAL files. Keep backups, downloaded files and the database private. Soft-deleted data remains recoverable.
- Pagination takes place on the API server. Date and deletion filters run in SQLite. Fuzzy matching, computed status and sorting run in Python over candidate rows, so this targets local registers.

## REST API

Base URL is `http://127.0.0.1:8000`. Use [Swagger UI](http://127.0.0.1:8000/docs) to explore the schema. Writes there affect your local records.

| Method | Path | Result |
| --- | --- | --- |
| GET | /health | Database connectivity, policy and sortable fields |
| GET | /issues | 200, list plus X-Total-Count before pagination |
| POST | /issues | 201, new loan |
| GET | /issues/{id} | 200, active loan |
| PUT | /issues/{id} | 200, updated loan |
| DELETE | /issues/{id} | 204, soft-deleted loan |
| POST | /issues/{id}/return | 200, returned loan with timestamp |
| POST | /issues/{id}/restore | 200, restored loan |
| GET | /stats | Counts, leaders, top five, daily volumes, upcoming loans and estimated fees |
| GET | /issues/export | UTF-8 CSV for the entire filtered selection |
| POST | /bulk | Apply return, delete or restore to an array of 1–100 IDs atomically |
| GET | /activity | Events newest first with limit and offset |

List, stats and CSV accept `q`, `status`, inclusive `start` and `end` issue dates, `deleted`, `sort` and `order`. GET /issues also accepts `limit` (1–500) and `offset` (default 0). Without a limit it retains the full-list response. Example: [first five overdue loans by deadline](http://127.0.0.1:8000/issues?status=Overdue&limit=5&offset=0&sort=due_date&order=asc).

Legacy POST and PUT bodies still work. Supply optional IDs and due_date when needed. Use `status: "Issued"` with `manual: false` for automatic detection or `manual: true` to keep a loan issued past its deadline.

```json
{
  "student_name": "Asha Rao",
  "book_title": "Dune",
  "issue_date": "2026-11-01",
  "status": "Issued",
  "student_id": "ST-102",
  "book_id": "BK-18",
  "due_date": "2026-11-15",
  "manual": false
}
```

Example bulk request body

```json
{"action":"return","ids":[1,2]}
```

Unknown or inactive IDs return 404. Invalid dates, identifiers, statuses and pagination parameters return 422.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The 4 original tests and 18 upgrade tests run against temporary databases. No live API is required. The FastAPI test client may issue a deprecation warning for HTTPX with the pinned versions.

## AI-assisted development log

OpenAI Codex helped interpret the assessment, implement the modules, generate regression tests and check browser output. The original brief asked for a Library Book Issue Tracker using SQLite. The upgrade prompt required “keep all existing endpoints backward compatible” and “ONLY FastAPI touches the database”.

| Observation | Change and verification |
| --- | --- |
| The initial test run preceded dependency installation. | Installed the runtime packages in the project environment and reran the original suite. |
| An early browser capture ran before the table appeared. | Allowed the register to finish loading before collecting evidence. |
| Legacy clients send four fields. | Kept optional fields and unpaginated reads compatible. Tested legacy updates and migration. |
| The first automated tab check captured the dashboard repeatedly. | Targeted actual tab controls, then checked all four views with synthetic loans. |
| Windows PowerShell blocked the launcher on the development machine. | Verified PowerShell 7 and added manual commands that require no policy changes. |
