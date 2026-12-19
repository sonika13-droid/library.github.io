# Library Book Issue Tracker

Local circulation register for the AI skill lab. The existing GitHub Pages site is independent. Run both Python services on the same computer. GitHub Pages cannot run Python or persist SQLite writes.

## Windows PowerShell

From the cloned repository run

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m unittest -v
.venv/Scripts/python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

In a second terminal in this folder run

```powershell
.venv/Scripts/python -m streamlit run app.py --server.address 127.0.0.1
```

Open [the register](http://127.0.0.1:8501) or [interactive API documentation](http://127.0.0.1:8000/docs). Stop each service with Ctrl+C. Use Python 3.13 with SQLite 3.35 or later.

## Demonstration

1. Add two loans for the same book and another for a different book.
2. Select a loan under Manage record and edit its status to Returned. Mark another Overdue. The librarian assigns statuses manually because no loan period was specified.
3. Check that the total stays at three, each status counts one, and the repeated title leads. Counts cover all saved rows, including returns. Tied titles are listed together, ignoring capitalization.
4. Search by student or title and filter by status. Filters affect only the register. Delete a test record and confirm the totals change.

Only FastAPI opens library.db, created beside api.py on first database access. Stop the API before copying the file for backup. The database is ignored by Git. Keep both services local because there is no authentication. Tests use isolated temporary files.

## AI development log

Codex (ChatGPT) interpreted the supplied assessment, generated the schema, endpoints, interface and test cases, and checked the running system. Prompt excerpts include “Library Book Issue Tracker”, “use sqllite” and “finish the report and the project”. The attached instructions added API-only storage and full CRUD. The initial environment lacked document packages and sandbox DNS blocked downloads. Installation was retried with network access in the project environment. See the report for verification and design decisions.
