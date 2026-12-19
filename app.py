"""Streamlit entry point for the local library desk."""
from datetime import date, timedelta
from pathlib import Path

import httpx
import streamlit as st

from ui.extras import desk_mode
from api_client import DEMO, call, get, read, report
from ui.common import STATUSES, goto, html, state
from ui.analytics import dashboard, insights
from ui.catalog import catalog, students
from ui.explorer import activity, explorer
from ui.loans import add_loan, register

st.set_page_config(page_title="Library Book Issue Tracker", page_icon="📚", layout="wide")
html("<style>" + Path(__file__).with_name("style.css").read_text(encoding="utf8") + "</style>")
state.setdefault("revision", 0)
state.setdefault("form_number", 0)
state.setdefault("saved", {})
today = date.today()
views = {
    "Dashboard": dashboard, "Catalog": catalog, "Register": register, "Add Loan": add_loan,
    "Students": students, "Database Explorer": explorer, "Insights": insights, "Activity Log": activity
}


def apply_filters(values: dict) -> None:
    state.loan_search = values.get("q", "")
    state.loan_status = values.get("status", "All")
    state.loan_dates = values.get("period", ())
    state.pop("jump", None)


def save_filter() -> None:
    label = state.filter_name.strip()
    if label:
        state.saved[label] = dict(q=state.loan_search, status=state.loan_status,
                                  period=state.loan_dates)
        state.filter_name = ""
        state.notice = "Filter saved for this session"


def filters() -> dict:
    st.subheader("Loan filters")
    st.caption("Dashboard, Register and Insights")
    q = st.text_input("Student or book", placeholder="Name, title or ID", key="loan_search",
                      max_chars=200).strip()
    status = st.selectbox("Status", ["All", *STATUSES], key="loan_status")
    period = st.date_input("Issue date range", (), min_value=date.min, max_value=today, key="loan_dates")
    st.button("Clear filters", on_click=apply_filters, args=({},), width="stretch")
    with st.expander("Saved filters"):
        start = today - timedelta(days=today.weekday())
        for name, values in [("All overdue", {"status": "Overdue"}),
                             ("Issued this week", {"period": (start, today)})]:
            st.button(name, on_click=apply_filters, args=(values,), width="stretch")
        for label, values in state.saved.items():
            st.button(label, key="preset_" + label, on_click=apply_filters,
                      args=(values,), width="stretch")
        st.text_input("Save current filters as", key="filter_name", max_chars=40)
        st.button("Save for this session", on_click=save_filter)
    result = {}
    if q:
        result["q"] = q
    if status != "All":
        result["status"] = status
    if period and len(period) == 2:
        result.update(start=str(period[0]), end=str(period[1]))
    return result


def global_search() -> None:
    term = st.text_input("Search library", placeholder="Books, students, loans…",
                         max_chars=200, icon=":material/search:").strip()
    if not term:
        return
    hits = get("/search", q=term)
    options = []
    for group, tab, field, label in [("books", "Catalog", "book_id", "title"),
                                     ("students", "Students", "student_id", "name"),
                                     ("issues", "Register", "issue_id", "book_title")]:
        for r in hits[group]:
            name = r[label] + (" · " + r["student_name"] if group == "issues" else "")
            options.append((tab, field, r[field], f"{tab} · {name} · {r[field]}"))
    if options:
        choice = st.selectbox(f"{len(options)} matches", options, format_func=lambda x: x[3])
        st.button("Open match", on_click=goto, args=choice[:3], width="stretch")
    else:
        st.caption("No match. Try a shorter spelling.")


html(f"""<div class="hero"><div class="brand-icon"><svg viewBox="0 0 48 48" fill="none"
stroke="currentColor" stroke-width="2.6" stroke-linejoin="round">
<path d="M24 14Q15 7 4 10V36Q15 33 24 40Q33 33 44 36V10Q33 7 24 14V40"/>
<path d="M10 17L18 19M10 24L18 26M30 19L38 17M30 26L38 24"/></svg></div>
<div class="brand"><strong>Library Book Issue Tracker</strong>
<div>Find a book, issue a loan and keep track of returns.</div></div>
<time>{today:%A, %d %B %Y}</time></div>""")

with st.sidebar:
    html('<div class="eyebrow">LIBRARY DESK</div>')
    try:
        state.policy = call("GET", "/health", timeout=3).json()
    except httpx.HTTPError as error:
        st.error("API offline")
        report(error)
    html('<div class="online">● &nbsp; API connected</div>')
    if DEMO:
        st.info("Demo library · separate data")
    desk_mode()
    global_search()
    st.divider()
    state.filters = filters()
    st.divider()
    st.caption(f"{state.policy['loan_days']} days per loan · {state.policy['max_loans']} active loans"
               f" · ₹{state.policy['daily_fee']:.2f} per late day")
    st.button("Refresh data", on_click=read.clear, icon=":material/refresh:", width="stretch")

if "notice" in state:
    st.toast(state.pop("notice"), icon="✅")
warning = state.pop("warning", None)
if warning:
    st.warning(warning)
tabs = st.tabs(list(views), key="section", on_change="rerun")
if state.get("jump", (None,))[0] != state.section:
    state.pop("jump", None)
for tab, render in zip(tabs, views.values()):
    if tab.open:
        with tab, st.spinner("Loading library…"):
            if state.viewer and state.section == "Add Loan":
                st.info("Viewer mode is on. Switch to Librarian mode to issue a loan.")
            else:
                render()
