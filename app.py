from collections import Counter
from datetime import date

import httpx
import streamlit as st

st.set_page_config(page_title="Library Book Issue Tracker", page_icon="📚", layout="wide")
states = ["Issued", "Returned", "Overdue"]


def request(method, path="", **kwargs):
    try:
        response = httpx.request(method, "http://127.0.0.1:8000/issues" + path,
                                 timeout=8, **kwargs)
        if response.status_code == 422:
            for error in response.json()["detail"]:
                st.error(f"{error['loc'][-1]} — {error['msg']}")
            st.stop()
        response.raise_for_status()
        return response.json() if response.content else None
    except httpx.HTTPError as error:
        st.error(f"Request failed. Check the API and refresh the register. {error}")
        st.stop()


def finish(message):
    st.session_state.notice = message
    st.rerun()


@st.dialog("Issue details")
def editor(row=None):
    item = row or {}
    with st.form("issue"):
        name = st.text_input("Student name", item.get("student_name", ""), max_chars=100)
        title = st.text_input("Book title", item.get("book_title", ""), max_chars=200)
        day = st.date_input("Issue date", date.fromisoformat(item["issue_date"]) if row else date.today(),
                            min_value=date.min, max_value=date.today())
        status = st.selectbox("Status", states, index=states.index(item.get("status", "Issued")))
        if st.form_submit_button("Save record", type="primary"):
            if not (name.strip() and title.strip() and day):
                st.error("Enter the student, book and issue date.")
                return
            request("PUT" if row else "POST", f"/{row['issue_id']}" if row else "",
                    json=dict(student_name=name, book_title=title, issue_date=day.isoformat(), status=status))
            finish("Record updated." if row else "Record added.")


@st.dialog("Delete record?")
def confirm(row):
    st.text(f"{row['book_title']} — {row['student_name']}")
    st.warning("This permanently removes the issue from all totals.")
    if st.button("Confirm deletion", type="primary"):
        request("DELETE", f"/{row['issue_id']}")
        finish("Record deleted.")


st.caption("BMSIT&M   /   LIBRARY SERVICES")
heading, action = st.columns([5, 1], vertical_alignment="center")
heading.title("Library Book Issue Tracker")
add = action.button("＋ Add record", type="primary", width="stretch")
if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))
rows = request("GET")
counts = Counter(r["status"] for r in rows)
titles = {}
for r in rows:
    titles.setdefault(r["book_title"].casefold(), []).append(r["book_title"])
peak = max(map(len, titles.values()), default=0)
for col, label, value in zip(st.columns(4), ["Total books issued", *states],
                             [len(rows), *(counts[s] for s in states)]):
    col.metric(label, value, border=True)
leaders = ", ".join(v[0] for v in titles.values() if len(v) == peak)
with st.container(border=True):
    st.caption("MOST ISSUED BOOK")
    st.text(f"{leaders}  ·  {peak} issue(s) per title" if peak else "No issues yet")
st.subheader("Issue register")
left, right = st.columns([3, 1])
query = left.text_input("Search", placeholder="Student or book title").strip().casefold()
state = right.selectbox("Filter by status", ["All", *states])
visible = [r for r in rows if state in ("All", r["status"]) and
           query in (r["student_name"] + " " + r["book_title"]).casefold()]
if add:
    editor()
if visible:
    st.dataframe(visible, hide_index=True, width="stretch", column_config=dict(
        issue_id="ID", student_name="Student", book_title="Book title",
        issue_date="Issue date", status="Status"))
    pick, edit, remove = st.columns([4, 1, 1], vertical_alignment="bottom")
    row = pick.selectbox("Manage record", visible,
        format_func=lambda r: f"#{r['issue_id']} · {r['student_name']} · {r['book_title']}")
    if edit.button("Edit", width="stretch"):
        editor(row)
    if remove.button("Delete", width="stretch"):
        confirm(row)
else:
    st.info("No matching records." if rows else "Add a record to start the register.")
