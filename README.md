# Library Book Issue Tracker

[![Python tests](https://github.com/sonika13-droid/library.github.io/actions/workflows/tests.yml/badge.svg)](https://github.com/sonika13-droid/library.github.io/actions/workflows/tests.yml)

[Explore the reading room](https://sonika13-droid.github.io/library.github.io/docs/) · [Visual QA](VISUAL-QA.md) · [Dark theme](screenshots/dark.png)

A local circulation desk for college libraries. Track copies, issue and renew loans, manage a waitlist and review outstanding fines. The public showcase uses demo screenshots. The original site remains available in [library.html](library.html).

[Demo](http://127.0.0.1:8502) · [Working library](http://127.0.0.1:8501) · [Manual test checklist](CHECKLIST.md) · [Known limitations](#known-limitations)

## Quick start on Windows

Install Python 3.13, Git and PowerShell 7. Skip the first two commands if you already have the repository open.

```powershell
git clone https://github.com/sonika13-droid/library.github.io.git
Set-Location library.github.io
.\run.ps1 -Demo
```

The launcher creates a virtual environment, installs dependencies, checks both services and opens the browser. Keep the terminal open. Press Ctrl+C to stop that instance. Add `-NoBrowser` to skip opening a tab.

| PowerShell command | Streamlit | FastAPI documentation | SQLite file |
|---|---|---|---|
| `.\run.ps1 -Demo` | [Demo desk](http://127.0.0.1:8502) | [Port 8001](http://127.0.0.1:8001/docs) | library-demo.db |
| `.\run.ps1` | [Working desk](http://127.0.0.1:8501) | [Port 8000](http://127.0.0.1:8000/docs) | library.db |

Run the two commands in separate terminals to use both desks. Each service binds to 127.0.0.1. Database files are excluded from Git.

### Manual startup if scripts are disabled

In the first terminal, run the following from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

In a second terminal in the same folder, start the interface.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

For a manual demo, set `$env:LIBRARY_DEMO="1"` in both terminals, use ports 8001 and 8502, and run `.\.venv\Scripts\python.exe seed.py --demo` after the API starts.

## Screenshots and features

![Demo dashboard showing 68 loans, upcoming deadlines and overdue estimates](screenshots/dashboard.png)

| View | What to try |
|---|---|
| [Dashboard](screenshots/dashboard.png) | Compare five animated counts, the weekly spotlight, top readers, upcoming deadlines and late loans. Copy a reminder for review. |
| [Catalog](screenshots/catalog.png) | Find a book by approximate title, author or ID. Filter by availability and genre. Import CSV, check history, download a [QR label](screenshots/qr.png) or reserve a copy. |
| [Register](screenshots/register.png) | Sort, page, export, renew, return or edit loans. Select several rows, recover deleted items and [report damage](screenshots/report.png). |
| [Add Loan](screenshots/add.png) | Search for a student and book or fill the form with Quick issue. |
| [Students](screenshots/profile.png) | Manage profiles and review active loans, reading history, fines and reservations. |
| [Database Explorer](screenshots/explorer.png) | Inspect columns, filter and sort rows, download tables, run a read-only SELECT and manage snapshots. |
| [Insights](screenshots/insights.png) | Compare daily or weekly activity, genres, departments, status distribution, leading titles and weekday patterns. Download a printable HTML summary. |
| [Activity Log](screenshots/activity.png) | Inspect changes in reverse chronological order with UTC timestamps. |

Global search opens a book, student or loan. Sidebar filters apply to Dashboard, Register and Insights. Save custom filters for the current browser session. Open Settings in the sidebar to choose Auto, Light or Dark, motion and font size. In Register, open Actions for an individual loan. In Add Loan, continue through Student, Book, Dates and Confirm before saving.

## Five-minute demonstration

1. Start a fresh demo with default settings. Expect **44 books across 8 genres**, **20 students across 5 departments** and **68 loans**. On seed day the counts are **12 Issued, 48 Returned and 8 Overdue**, with **₹144 owed** and **3 due soon**. Dates stay fixed, so later sessions can show different totals by status.
2. Run `.\.venv\Scripts\python.exe seed.py --demo` again. Expect a no-change message. The original 68 rows remain. The seed transaction records completion in the audit log.
3. Search for **Dune**. It leads with 10 issues and all three copies checked out. Open its QR label to see the ID `DEMO-B001`. Add Tara Jain to the waitlist.
4. Return an active copy of Dune. The total stays at 68, Returned rises to 49 and Tara is ready. Open her reservation, choose **Issue reserved copy** and save. The total becomes 69 and the reservation disappears.
5. Check Tara's student profile and the latest audit entries. Export the register and compare the filtered row count with the CSV. For further checks, use [CHECKLIST.md](CHECKLIST.md).

The sample script without `--demo` targets the working API. It refuses a nonempty register unless you deliberately use `--append`. Use the separate demo for practice.

## Architecture

```mermaid
flowchart LR
  U[Local browser] --> S[Streamlit app.py and ui]
  S --> C[api_client.py / HTTPX]
  C --> A[FastAPI api.py]
  D[seed.py command] --> A
  A --> R[Books, students, issues, extras and admin routes]
  R --> V[Validation and circulation rules]
  V --> DB[database.py]
  R --> DB
  DB --> Q[(SQLite)]
```

FastAPI owns database access. Streamlit caches reads for 12 seconds and clears them after UI writes. The API uses bound values, foreign keys, WAL and transactions for stock changes, audit entries and bulk actions.

### Schema

[Base schema](schema.sql) · [Version 4 extension](schema_v4.sql) · [Migration code](database.py)

| Table | Primary key | Other columns and constraints |
|---|---|---|
| books | book_id | title, author, isbn (unique), category, publisher, year, total_copies, available_copies between zero and total |
| students | student_id | name, department, year, email, phone |
| issues | issue_id | student_id and book_id reference their parent tables. student_name, book_title, issue_date, due_date, status, manual, return_date, renewal_count, fine_amount, fine_paid, deleted_at, condition, replacement_cost |
| reservations | reservation_id | book_id and student_id reference their parent tables and form a unique pair. created_at records queue entry |
| audit_log | id | entity, entity_id, action, details, timestamp |

First use creates or migrates the database. Back up older files before upgrading. Migration links legacy names and titles to catalog records and infers enough copies for outstanding loans, with a minimum of one. Review inferred inventory and ambiguous names. Unknown historical return timestamps stay blank.

### Policy and configuration

Set environment variables in the launch terminal before running the launcher.

| Variable | Default | Effect |
|---|---|---|
| LOAN_DAYS | 14 | Calendar days for a new deadline or renewal. Existing deadlines remain fixed. |
| MAX_LOANS | 3 | Maximum active loans per student |
| DAILY_FEE | 2.00 | Rupees per day past the due date |
| LIBRARY_PIN | unset | If set, the UI starts in Viewer mode. Enter the PIN to enable edits. |

Automatic status changes the day after a deadline. Manual Issued suppresses that change. Manual Overdue can flag an item early, with zero late days until its deadline passes. Returning freezes the late fee. Marking it paid removes it from outstanding fines. Lost and damaged are separate copy conditions. Replacement estimates do not enter fines.

A loan may be renewed twice unless another reader is waiting or the copy has an open report. The waitlist prioritizes earlier reservations. Soft deletion releases an active copy. Restore rechecks stock, reservations and loan limits. Historical returns still count toward circulation.

## REST API

Open [Swagger UI](http://127.0.0.1:8000/docs) for request schemas or use [the demo API](http://127.0.0.1:8001/docs) for practice. Writes affect the selected database. Successful reads return 200, new records 201 and deletes 204. Missing records return 404, business conflicts 409 and invalid inputs 422.

| Method | Path | Operation |
|---|---|---|
| GET | /health | Connectivity, policy values and sortable fields |
| GET | /search | Global search with q |
| GET | /stats | Counts, top titles and readers, daily loans, genres, departments, overdue percentage, duration, never-borrowed books and fines |
| GET | /books | List or filter by q, category and available_only |
| GET | /books/search | Fuzzy catalog search with the same filters |
| POST | /books | Create a book |
| GET | /books/{book_id} | Read book and availability |
| PUT | /books/{book_id} | Update metadata and stock |
| DELETE | /books/{book_id} | Remove an unreferenced book |
| GET | /books/{book_id}/history | Loan history including soft deletions |
| POST | /books/import | Upload CSV file. validate_only defaults to true. Set false to commit all valid rows together |
| GET | /students | List or search by q |
| POST | /students | Create a reader |
| GET | /students/{student_id} | Read a profile |
| PUT | /students/{student_id} | Update a profile |
| DELETE | /students/{student_id} | Remove an unreferenced student |
| GET | /students/{student_id}/loans | Student loan history |
| GET | /issues | List loans with X-Total-Count before pagination |
| POST | /issues | Issue a book |
| GET | /issues/{issue_id} | Read a nondeleted loan |
| PUT | /issues/{issue_id} | Update loan, override status or record fine payment |
| DELETE | /issues/{issue_id} | Soft-delete |
| POST | /issues/{issue_id}/return | Record return and release stock |
| POST | /issues/{issue_id}/renew | Extend the deadline |
| POST | /issues/{issue_id}/restore | Recover a deleted loan |
| POST | /issues/{uid}/condition | Report Lost, Damaged or Recovered with optional replacement_cost |
| GET | /issues/export | Export all matching loans as CSV |
| POST | /bulk | Apply return, delete or restore to 1–100 IDs atomically |
| GET | /reservations | Queue positions and readiness, optionally by student_id or book_id |
| POST | /reservations | Reserve an unavailable title with book_id and student_id |
| DELETE | /reservations/{uid} | Cancel a hold |
| GET | /activity | Legacy loan events with limit and offset |
| GET | /audit | All events with limit and offset |
| GET | /export/{table}.csv | Full application table as CSV |
| GET | /admin/tables | Names, row counts and columns |
| GET | /admin/table/{name} | Paginated stored rows with X-Total-Count |
| POST | /admin/query | One SELECT with sql and optional limit |
| GET | /admin/backup | Download a consistent database snapshot |
| POST | /admin/restore | Upload a compatible snapshot as file to replace the current records |
| POST | /admin/seed | Populate once. demo must match target. append explicitly allows a nonempty register |

Loans, statistics and filtered CSV accept q, status, inclusive issue dates start and end, deleted, sort and order (asc or desc). GET /issues also accepts limit from 1 to 500 and offset from 0. Omitting limit preserves full-list reads.

Example loan request for POST /issues

```json
{"student_id":"DEMO-S006","book_id":"DEMO-B044","issue_date":"2026-01-01","status":"Issued","manual":false}
```

Use a current issue date for a new loan. Legacy requests with student_name and book_title also work. A newly inferred free-text title defaults to three copies. Prefer exact IDs for inventory control.

## Tests and verification

Run from the repository root after dependencies are installed. Both services may be stopped.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

The 45 tests use temporary databases. The four original tests cover the loan lifecycle and validation. Additional suites check policy, search, analytics, pagination, stock, backups, migrations, audit history, SQL restrictions, imports, waitlists, reports and demo consistency. [GitHub Actions](.github/workflows/tests.yml) runs the tests on Windows with Python 3.13.

## Troubleshooting

| Symptom | Action |
|---|---|
| PowerShell blocks run.ps1 | Use PowerShell 7 or the manual startup commands above. |
| Port already in use | Open the existing local URL or stop the previous launcher with Ctrl+C. |
| API offline | Check the matching /health endpoint on 8000 or 8001. Restart the matching API and click Retry. |
| Records appear missing | Check the demo banner, sidebar filters and Recently deleted. After external writes, select Refresh data. |
| Loan rejected | Check copy availability, waitlist priority, student limit and open reports. |
| Invalid CSV | Use a UTF-8 file with a title header and unique normalized ISBNs. Preview first. Maximum 5 MB and 5,000 rows. |
| Restore rejected | Use a matching v3 or v4 SQLite snapshot up to 50 MB. Save a current backup first. |

## Known limitations

- The PIN limits UI editing only. The local API has no authentication. Keep both services on loopback and store snapshots and exports privately.
- Saved filters last for one browser session. Reminders are copy-ready text only. The app does not send messages or process payments.
- QR codes contain book IDs. Cover artwork is generated locally. ISBN validation checks format and uniqueness without verifying the checksum.
- Fuzzy search and some custom table sorts process matching rows in memory. Stored rows can differ from dynamically computed fines and overdue labels. The SQL console permits approved functions and a single SELECT with a maximum of 500 rows and a one-second execution budget.
- Reservations do not expire automatically. Copy reports require manual clearance. The app tracks counts per catalog title without individual copy barcodes.
- Demo data ages over time. A repeat seed preserves edits. The API backup download has no size cap, but restore accepts up to 50 MB.

## AI-assisted development log

OpenAI Codex helped interpret the course brief, implement features and generate tests. The following entries summarize the prompts and checks.

| Request | Implementation and verification |
|---|---|
| Build the five-feature issue tracker using SQLite | Added Streamlit forms and FastAPI CRUD. An initial missing FastAPI import was resolved by installing dependencies in the virtual environment. |
| Preserve existing endpoints while adding circulation rules | Split validation, database access and routes. Tested legacy schemas, due dates, stock conflicts and rollback. |
| Redesign the interface with eight views | Corrected a duplicate HTTP timeout argument and checked actual tab navigation in Chrome using temporary records. |
| Add repeatable sample data and optional extras | Isolated demo ports and storage, verified repeat seeding, and tested waitlist priority, QR display and copy recovery. |
| Verify and document the final project | Added eight integration tests, ran all 45 offline and checked the API reference against the generated OpenAPI paths. |

## Design system

The reading room uses cream (#F6F0E4), parchment (#EBE0CB), sand (#D9C7A3), terracotta (#C2603A), clay (#A0452A), umber (#3B2A20) and bark (#6B5444). Ochre (#D49A2A), moss (#5E6B3A) and brick (#9E3B2E) pair with text for loan status. Olive (#8A8F4E) adds botanical detail. The dark palette uses espresso surfaces (#1E1612 and #2A1F18) with warm ivory (#EFE5D2).

Fraunces sets headings, DM Sans handles the interface and JetBrains Mono distinguishes numbers and IDs. Spacing follows 4, 8, 12, 16, 24 and 32 px steps with fluid gaps. Cards use 16–24 px corners and brown shadows.

[ui/theme.py](ui/theme.py) provides the hero, KPI cards, pills, covers, progress rings, skeleton and empty state. Add a helper there, escape all supplied strings and style a named class in [assets/theme.css](assets/theme.css). Use native Streamlit controls for actions. Add the reveal class for the observer in [assets/motion.js](assets/motion.js), keep the content visible without JavaScript, and check keyboard focus, both themes and reduced motion.

The [static showcase](docs/index.html) uses the same assets and demo screenshots. Publish the repository root via GitHub Pages so its relative links resolve. The public site does not launch Python or connect to private records.
