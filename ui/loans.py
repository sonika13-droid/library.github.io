"""Issue, renew, return and recover loans without opening SQLite."""
from datetime import date, timedelta

import streamlit as st

from api_client import get, page, write
from ui.extras import copy_status, incident
from ui.analytics import empty, printable
from ui.common import badge, goto, html, safe, short_date, state, stock, url_id


def parse_quick() -> None:
    """Resolve unambiguous substrings only. Always require review before saving."""
    parts = state.quick.strip().split(" - ", 1)
    if len(parts) != 2 or not all(p.strip() for p in parts):
        state.quick_error = "Separate the student and title with a spaced hyphen, for example Asha - Dune."
        return
    matched = {}
    for part, path, uid, label in [(parts[0], "/students", "student_id", "name"),
                                    (parts[1], "/books", "book_id", "title")]:
        term = part.strip().casefold()
        pool = get(path)
        hits = [r for r in pool if term == r[uid].casefold()]
        hits = hits or [r for r in pool if term == r[label].casefold()]
        hits = hits or [r for r in pool if term in r[label].casefold()]
        if len(hits) != 1:
            state.quick_error = f"{len(hits)} matches for {part}. Use an exact ID or choose manually."
            return
        matched[uid] = hits[0][uid]
    state.pending_loan = matched
    state.form_number += 1
    state.pop("quick_error", None)


def editor(row: dict | None = None) -> None:
    books = {r["book_id"]: r for r in get("/books")}
    people = {r["student_id"]: r for r in get("/students")}
    if not books or not people:
        st.info("A loan needs a book and a student. Create the missing records first.")
        if not books:
            st.button("Go to Catalog", on_click=goto, args=("Catalog",))
        if not people:
            st.button("Go to Students", on_click=goto, args=("Students",))
        return
    initial = row or state.get("pending_loan", {})
    prefix = f"edit_{initial.get('issue_id',0)}_{state.form_number}_{state.revision}_"
    step_key = prefix+"stage"
    step = state.setdefault(step_key, 0)
    if not row:
        labels = ["Student", "Book", "Dates", "Confirm"]
        html('<div class="steps">' + "".join(
            f'<span class="{"on" if n == step else "done" if n < step else ""}">{n+1} · {text}</span>'
            for n,text in enumerate(labels)) + '</div>')
    def zone(n):
        if row:
            return st.container()
        return st.container(key="zone_"+str(n)+("_visible" if step==n else "_hidden"))
    a,b = zone(0), zone(1)
    sid = initial.get("student_id")
    bid = initial.get("book_id")
    student = a.selectbox("Student", list(people), index=list(people).index(sid) if sid in people else None,
                          format_func=lambda k: f"{people[k]['name']} · {k}",
                          placeholder="Search by name or student ID", key=prefix+"student")
    book = b.selectbox("Book", list(books), index=list(books).index(bid) if bid in books else None,
                       format_func=lambda k: f"{books[k]['title']} · {k}",
                       placeholder="Search by title or book ID", key=prefix+"book")
    active = []
    if student:
        active = [r for r in get("/students/"+url_id(student)+"/loans")
                  if not r["deleted_at"] and r["status"] != "Returned"]
        a.caption(f"{len(active)} of {state.policy['max_loans']} active loans")
    if book:
        with b:
            html(stock(books[book]))
        if any(r["book_title"].casefold() == books[book]["title"].casefold()
               and r["issue_id"] != initial.get("issue_id") for r in active):
            st.warning("This reader already has a copy of the same title.")
    dates = zone(2)
    a,b = dates.columns(2)
    day = a.date_input("Issue date", date.fromisoformat(row["issue_date"]) if row else date.today(),
                       min_value=date.min, max_value=date.today(), key=prefix+"day")
    if not day:
        st.warning("Choose the day the student borrowed the book.")
        return
    due = (date.fromisoformat(row["due_date"]) if row and row["issue_date"] == str(day)
           else day + timedelta(days=state.policy["loan_days"]))
    deadline = b.date_input("Due date", due, min_value=day, max_value=date.max, key=prefix+str(day))
    modes = ["Automatic", "Issued", "Overdue", "Returned"]
    mode = row["status"] if row and (row["manual"] or row["status"] == "Returned") else "Automatic"
    choice = dates.radio("Status", modes, index=modes.index(mode), key=prefix+"choice", horizontal=True)
    dates.caption("Automatic marks a loan overdue the day after its deadline. Issued overrides this rule.")
    paid = bool(row and row["fine_paid"])
    if row and row["fine_amount"]:
        paid = st.checkbox(f"Fine paid · ₹{row['fine_amount']:.2f}", value=paid, key=prefix+"paid")
    same = row and row["book_id"] == book and row["status"] != "Returned"
    unavailable = book and not books[book]["available_copies"] and not same and choice != "Returned"
    if not row:
        reader = safe(people[student]["name"]) if student else "Choose a student"
        title = safe(books[book]["title"]) if book else "Choose a title"
        html(f'<div class="summary"><small>LOAN SUMMARY</small><h3>{title}</h3>{reader} · {choice}'
             f'<div>{day} → {deadline or "Choose deadline"}</div></div>')
        if step > 0:
            st.button("Back", on_click=state.update, kwargs={step_key:step-1})
        if step < 3:
            valid = [student, book, deadline][step]
            st.button("Continue", type="primary", disabled=not valid,
                      on_click=state.update, kwargs={step_key:step+1})
            if not valid:
                st.caption(["Choose a student to continue.","Choose a book to continue.","Select a valid deadline."][step])
            return
    if unavailable:
        st.warning("No copies available. Choose another book or record a past return.")
        return
    if st.button("Save changes" if row else "Save loan", type="primary", key=prefix+"save"):
        if not (student and book and deadline):
            st.error("Select a student, a book and a due date.")
            return
        payload = dict(student_id=student, book_id=book, issue_date=str(day), due_date=str(deadline),
                       status="Issued" if choice == "Automatic" else choice,
                       manual=choice in ("Issued", "Overdue"), fine_paid=paid)
        write("PUT" if row else "POST", f"/issues/{row['issue_id']}" if row else "/issues",
              payload, "Loan updated" if row else "Loan added")


def add_loan() -> None:
    st.subheader("Issue a book")
    with st.container(border=True):
        a, b = st.columns([4, 1], vertical_alignment="bottom")
        a.text_input("Quick issue", placeholder="Asha - Dune", key="quick", max_chars=350)
        b.button("Fill details", on_click=parse_quick, width="stretch")
        if "quick_error" in state:
            st.info(state.quick_error)
        st.caption("Use a name and title, or two IDs. Review the selection before saving.")
    with st.container(border=True):
        editor()


@st.dialog("Loan details", width="large")
def detail(r: dict) -> None:
    html(f"""<b>#{r['issue_id']}</b> &nbsp; {badge(r['status'])} · {r['renewal_count']} of 2 renewals
    · {r['days_overdue']} days overdue · ₹{r['fine_amount']:.2f}""")
    if r["return_date"]:
        st.caption("Returned " + r["return_date"])
    copy_status(r)
    if not state.viewer and not r["condition"]:
        editor(r)


@st.dialog("Move to Recently deleted?")
def confirm(rows: list) -> None:
    for r in rows:
        st.text(f"#{r['issue_id']} · {r['student_name']} — {r['book_title']}")
    st.caption("These loans can be restored from the Register, subject to availability.")
    if st.button("Confirm deletion", type="primary"):
        write("POST", "/bulk", dict(action="delete", ids=[r["issue_id"] for r in rows]),
              "Moved to Recently deleted")


def loan_line(r: dict, deleted: bool) -> bool:
    uid = r["issue_id"]
    with st.container(key=f"loanrow_{uid}"):
        box, info, dates, status, menu = st.columns([.5, 3, 2, 1.6, 1.35], vertical_alignment="center")
        selected = not state.viewer and not r["condition"] and box.checkbox(f"Select {uid}", key=f"pick{state.revision}_{uid}",
                                label_visibility="collapsed")
        with info:
            html(f"""<div class="record"><b>{safe(r['book_title'])}</b> · #{uid}<br>
            {safe(r['student_name'])}<div class="muted">{safe(r['student_id'])} · {safe(r['book_id'])}</div></div>""")
        dates.caption(f"Issued {short_date(r['issue_date'])}  \nDue {short_date(r['due_date'])}")
        with status:
            html(badge(r["status"]))
            copy_status(r)
            if r["status"] == "Overdue" or r["fine_amount"]:
                late = f"{r['days_overdue']}d late · " if r["status"] == "Overdue" else ""
                st.caption(f"{late}₹{r['fine_amount']:.2f}" +
                           (" paid" if r["fine_paid"] else ""))
        with menu.popover("Actions", key=f"actions{uid}", help=f"Loan {uid} actions"):
            if deleted:
                st.caption("Deleted " + short_date(r["deleted_at"]))
                if not state.viewer and st.button("Restore", key=f"restore{uid}"):
                    write("POST", f"/issues/{uid}/restore", {}, "Loan restored")
            else:
                if st.button("Details", key=f"open{uid}"):
                    detail(r)
                if state.viewer:
                    return False
                if r["status"] != "Returned":
                    if st.button("Review report" if r["condition"] else "Report copy", key=f"report{uid}"):
                        incident(r)
                    if r["condition"]:
                        return False
                    if st.button("Renew", key=f"renew{uid}", disabled=r["renewal_count"] >= 2,
                                 help=f"{r['renewal_count']} of 2 renewals used"):
                        write("POST", f"/issues/{uid}/renew", {}, "Loan renewed")
                    if st.button("Mark as returned", key=f"return{uid}", type="primary"):
                        write("POST", f"/issues/{uid}/return", {}, "Book returned")
                if st.button("Delete", key=f"delete{uid}"):
                    confirm([r])
    return selected


def register() -> None:
    if state.get("jump"):
        st.button("← Back to register", on_click=goto, args=("Register",))
        loan_line(get(f"/issues/{state.jump[2]}"), False)
        return
    deleted = st.radio("View", ["Active register", "Recently deleted"], horizontal=True,
                       label_visibility="collapsed") == "Recently deleted"
    a, b, c = st.columns([2, 2, 1])
    sort = a.selectbox("Sort by", state.policy["fields"], index=5,
                       format_func=lambda s: s.replace("_", " ").title())
    order = b.selectbox("Order", ["desc", "asc"], format_func=lambda s: "Descending" if s == "desc" else "Ascending")
    size = c.selectbox("Rows", [5, 10, 25, 50])
    params = dict(state.filters, deleted=deleted, sort=sort, order=order)
    if state.get("scope") != (params, size):
        state.scope = (params, size)
        state.page = 1
    index = state.get("page", 1)
    rows, total = page("/issues", **params, limit=size, offset=(index-1)*size)
    pages = max(1, (total+size-1)//size)
    if index > pages:
        state.page = pages
        st.rerun()
    if not total:
        if deleted:
            st.info("No deleted loans in this selection. Try clearing the loan filters.")
        else:
            empty()
        return
    a, b, c = st.columns(3, vertical_alignment="bottom")
    a.number_input(f"Page of {pages} · {total} loans", 1, pages, key="page")
    b.download_button("Download CSV", get("/issues/export", **params), "loans.csv", "text/csv",
                      on_click="ignore")
    if not deleted:
        c.download_button("Printable summary", printable(get("/stats", **state.filters)),
                          "summary.html", "text/html", on_click="ignore")
    if not state.viewer:
        st.caption("Select loans on this page to act on them together.")
    controls = st.container(horizontal=True,key="bulkbar")
    html('<div class="ledger"><span>Student &amp; book</span><span>Loan dates</span><span>Status</span><span>Actions</span></div>')
    selected = [r for r in rows if loan_line(r, deleted)]
    if state.viewer:
        return
    if not selected:
        return
    ids = [r["issue_id"] for r in selected]
    with controls:
        st.write(f"{len(ids)} selected")
        if not deleted and st.button("Mark selected returned", disabled=not ids):
            write("POST", "/bulk", dict(action="return", ids=ids), "Loans returned")
        if st.button("Restore selected" if deleted else "Delete selected", disabled=not ids):
            if deleted:
                write("POST", "/bulk", dict(action="restore", ids=ids), "Loans restored")
            else:
                confirm(selected)
