"""Read-only table browser, reporting console, snapshots and audit timeline."""
from datetime import datetime
from hashlib import sha256

import streamlit as st

from api_client import get, request, write
from ui.common import data_grid, html, page_number, safe, state

EXAMPLES = {
    "Available books": "SELECT title, author, available_copies FROM books WHERE available_copies > 0 ORDER BY title",
    "Students by department": "SELECT department, COUNT(*) AS readers FROM students GROUP BY department",
    "Active loans": "SELECT student_name, book_title, due_date FROM issues WHERE deleted_at IS NULL AND status != 'Returned' ORDER BY due_date",
    "Recent changes": "SELECT timestamp, entity, action FROM audit_log ORDER BY id DESC LIMIT 20",
}


def console() -> None:
    with st.expander("Read-only SQL console"):
        st.caption("One SELECT on library tables. Up to 500 rows and one second of query time.")
        example = st.selectbox("Example query", list(EXAMPLES))
        sql = st.text_area("SQL", EXAMPLES[example], key="sql_" + example, max_chars=8000)
        limit = st.number_input("Row limit", 1, 500, 100)
        if st.button("Run SELECT", type="primary"):
            state.pop("sql_result", None)
            if not sql.strip():
                st.error("Enter a SELECT query.")
                return
            result = request("POST", "/admin/query", json=dict(sql=sql, limit=limit)).json()
            state.sql_result = (sql, limit, result)
        if state.get("sql_result", ())[:2] == (sql, limit):
            result = state.sql_result[2]
            st.caption(f"{len(result['rows'])} rows returned")
            data_grid(result["columns"], result["rows"])


@st.dialog("Replace the library database?")
def confirm_restore(data: bytes) -> None:
    st.warning("This replaces all books, students, loans and audit entries with the selected snapshot.")
    st.caption(f"File fingerprint · {sha256(data).hexdigest()[:16]}")
    agreed = st.checkbox("I saved a current backup and want to replace the database.")
    if st.button("Restore snapshot", type="primary", disabled=not agreed):
        write("POST", "/admin/restore", None, "Snapshot restored",
              files={"file": ("library.db", data, "application/octet-stream")})


def snapshots() -> None:
    with st.expander("Backup and restore"):
        st.caption("Backups contain student contact details. Store downloads privately.")
        if st.button("Prepare backup"):
            state.snapshot = (datetime.now(), request("GET", "/admin/backup").content)
        if "snapshot" in state:
            timestamp, data = state.snapshot
            st.download_button("Download backup", data, f"library-{timestamp:%Y%m%d-%H%M%S}.db",
                               "application/octet-stream", on_click="ignore")
        upload = st.file_uploader("Restore a version 3 or 4 snapshot · up to 50 MB", type="db", max_upload_size=50,
                                  key=f"restore_file_{state.revision}")
        if upload:
            if upload.size > 50_000_000:
                st.error("Choose a database file up to 50 MB.")
            elif st.button("Review restore"):
                confirm_restore(upload.getvalue())


def explorer() -> None:
    st.subheader("Database Explorer")
    tables = {t["name"]: t for t in get("/admin/tables")}
    a, b, c, d = st.columns([1.5, 1.6, 1, 1])
    table = a.selectbox("Table", list(tables))
    meta = tables[table]
    fields = [col["name"] for col in meta["columns"]]
    sort = b.selectbox("Sort column", fields, key="sort_" + table)
    desc = c.selectbox("Order", ["Ascending", "Descending"]) == "Descending"
    size = d.selectbox("Page size", [10, 25, 50, 100])
    st.caption(f"{meta['row_count']} stored rows · {len(fields)} columns · Includes soft-deleted records. "
               "Stored status and fines can differ from live calculations in the Register.")
    with st.expander("Column information"):
        st.dataframe(meta["columns"], hide_index=True, width="stretch")
    with st.expander("Show, hide or filter columns"):
        shown = st.multiselect("Visible columns", fields, default=fields, key="show_" + table)
        chosen = st.multiselect("Filter columns", fields, key="choose_" + table)
        criteria = {key: st.text_input(f"{key} contains", key=f"filter_{table}_{key}").casefold()
                    for key in chosen}
    path = "/admin/table/" + table
    scope = (table, size, sort, desc, criteria)
    if sort == fields[0] and not desc and not criteria:
        offset = page_number(meta["row_count"], size, "db_page", scope)
        rows = get(path, limit=size, offset=offset)
    else:
        # The table endpoint pages by key. Sort and filter the entire result, not just one page.
        all_rows = []
        for start in range(0, meta["row_count"], 500):
            all_rows.extend(get(path, limit=500, offset=start))
        matched = [r for r in all_rows if all(term in safe_value(r[field]) for field, term in criteria.items())]
        matched.sort(key=lambda r: (r[sort] is not None,
                                    r[sort].casefold() if isinstance(r[sort], str) else r[sort]),
                     reverse=desc)
        offset = page_number(len(matched), size, "db_page", scope)
        rows = matched[offset:offset+size]
    if not shown:
        st.info("Choose at least one visible column.")
    elif not rows:
        st.info("No rows to display. Adjust the column filters or choose another table.")
    else:
        data_grid(shown, [[row[k] for k in shown] for row in rows])
    st.download_button("Download full table CSV", get(f"/export/{table}.csv"), f"{table}.csv",
                       "text/csv", on_click="ignore")
    console()
    if not state.viewer:
        snapshots()


def safe_value(value) -> str:
    return str(value).casefold() if value is not None else ""


def activity() -> None:
    st.subheader("Activity Log")
    st.caption("All changes · newest first · timestamps in UTC")
    index = st.number_input("Event page", 1, step=1)
    rows = get("/audit", limit=25, offset=(index-1)*25)
    if not rows:
        st.info("No events on this page. Return to the first page or add a record.")
    for row in rows:
        html(f"""<div class="line"><div><b>{safe(row['action'].title())}</b> · {safe(row['entity'])}
        <div class="muted">{safe(row['entity_id'])}</div></div>
        <time>{safe(row['timestamp'][:19].replace("T", " "))}</time></div>""")
        if row["details"] != "{}":
            with st.expander(f"Event #{row['id']} details"):
                st.code(row["details"], language="json", wrap_lines=True)
