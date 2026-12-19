"""Book and reader management. All mutations use the local HTTP client."""
import re
from ui.theme import book_card, empty_state

import streamlit as st

from api_client import get, request, write
from ui.extras import book_tools, waiting
from ui.common import goto, history, html, page_number, safe, state, stock, url_id

ID_PATTERN = r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,39}"


@st.dialog("Remove record?")
def remove(record: dict, book: bool) -> None:
    label, uid, path = (("title", "book_id", "/books/") if book
                        else ("name", "student_id", "/students/"))
    st.text(f"{record[label]} · {record[uid]}")
    st.warning("This removes the record permanently. Records with loan history are protected.")
    if st.button("Confirm removal", type="primary"):
        write("DELETE", path + url_id(record[uid]), None, "Record removed")


@st.dialog("Book details", width="large")
def book_editor(book: dict | None = None) -> None:
    item = book or {}
    with st.form("book_fields"):
        title = st.text_input("Title", item.get("title", ""), max_chars=200)
        a, b = st.columns(2)
        uid = a.text_input("Book ID", item.get("book_id", ""), disabled=bool(book),
                           placeholder="Generated if blank")
        isbn = b.text_input("ISBN", item.get("isbn") or "", placeholder="10 or 13 digits")
        author = a.text_input("Author", item.get("author", ""), max_chars=150)
        category = b.text_input("Category", item.get("category", "Unclassified"), max_chars=100)
        publisher = a.text_input("Publisher", item.get("publisher", ""), max_chars=150)
        year = b.number_input("Publication year", 1, 9999, value=item.get("year"), step=1)
        copies = st.number_input("Total copies", 0, 1000000, value=item.get("total_copies", 1))
        st.caption("Use a unique ID with up to 40 letters, digits or . _ / - characters.")
        if st.form_submit_button("Save book", type="primary"):
            uid = uid.strip()
            if not title.strip() or not category.strip():
                st.error("Enter a title and category.")
                return
            if uid and not re.fullmatch(ID_PATTERN, uid):
                st.error("Start the book ID with a letter or number and remove spaces.")
                return
            payload = dict(book_id=uid or None, title=title, isbn=isbn or None, author=author,
                           category=category, publisher=publisher, year=year, total_copies=copies)
            write("PUT" if book else "POST", "/books/" + url_id(uid) if book else "/books",
                  payload, "Book saved")


@st.dialog("Student details", width="large")
def student_editor(student: dict | None = None) -> None:
    item = student or {}
    with st.form("student_fields"):
        a, b = st.columns(2)
        name = a.text_input("Name", item.get("name", ""), max_chars=100)
        uid = b.text_input("Student ID", item.get("student_id", ""), disabled=bool(student),
                           placeholder="Generated if blank")
        department = a.text_input("Department", item.get("department", "Unassigned"), max_chars=100)
        year = b.number_input("Study year", 1, 12, value=item.get("year"), step=1)
        email = a.text_input("Email", item.get("email") or "", placeholder="Optional")
        phone = b.text_input("Phone", item.get("phone") or "", placeholder="Optional")
        st.caption("A phone number or email address makes it easier to follow up on late loans.")
        if st.form_submit_button("Save student", type="primary"):
            uid = uid.strip()
            if not name.strip() or not department.strip():
                st.error("Enter a student name and department.")
                return
            if uid and not re.fullmatch(ID_PATTERN, uid):
                st.error("Start the ID with a letter or number. Use up to 40 characters without spaces.")
                return
            payload = dict(student_id=uid or None, name=name, department=department,
                           year=year, email=email.strip() or None, phone=phone.strip() or None)
            write("PUT" if student else "POST", "/students/" + url_id(uid) if student else "/students",
                  payload, "Student saved")


@st.dialog("Import books", width="large")
def import_books() -> None:
    st.caption("UTF-8 CSV · 5 MB maximum · 5,000 books. Only title is required.")
    st.code("book_id,title,author,isbn,category,publisher,year,total_copies", language=None)
    upload = st.file_uploader("Choose CSV", type=["csv"], key=f"import_{state.revision}")
    if upload:
        files = {"file": ("books.csv", upload.getvalue(), "text/csv")}
        if st.button("Validate CSV"):
            result = request("POST", "/books/import", params={"validate_only": True}, files=files).json()
            state.csv_preview = (upload.file_id, result)
        if state.get("csv_preview", (None,))[0] == upload.file_id:
            result = state.csv_preview[1]
            if result["errors"]:
                st.error("Correct the following rows before importing.")
                st.dataframe(result["errors"], hide_index=True)
            else:
                st.success(f"{result['validated']} valid books. Previewing up to 20.")
                st.dataframe(result["preview"], hide_index=True)
                if st.button("Import verified books", type="primary"):
                    write("POST", "/books/import", None, "Books imported",
                          params={"validate_only": False}, files=files)


def book_detail(uid: str) -> None:
    st.button("← All books", on_click=goto, args=("Catalog",))
    book = get("/books/" + url_id(uid))
    rows = get("/books/" + url_id(uid) + "/history")
    with st.container(border=True):
        html(f"<h3>{safe(book['title'])}</h3>{stock(book)}")
        st.text(" · ".join(str(v) for v in [book["author"], book["category"], book["publisher"],
                                          book["year"]] if v))
        st.caption(f"ID {uid} · ISBN {book['isbn'] or 'unlisted'}")
        with st.container(horizontal=True):
            st.button("Issue this book", type="primary", disabled=state.viewer or not book["available_copies"],
                      on_click=goto, args=("Add Loan", "book_id", uid))
            if not state.viewer and st.button("Edit book"):
                book_editor(book)
            if not state.viewer and st.button("Remove book"):
                remove(book, True)
    book_tools(book)
    st.subheader("Full loan history")
    history(rows)


def catalog() -> None:
    if state.get("jump"):
        book_detail(state.jump[2])
        return
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Catalog", width="stretch")
        if not state.viewer and st.button("Import CSV"):
            import_books()
        if not state.viewer and st.button("Add book", type="primary"):
            book_editor()
    books = get("/books")
    queue = get("/reservations")
    if queue:
        with st.expander(f"Waitlist · {len(queue)} reservations · {sum(r['ready'] for r in queue)} ready"):
            waiting(queue)
    if not books:
        empty_state("Add the first book or import a catalog CSV to begin.")
        return
    a, c = st.columns([3, 1], vertical_alignment="bottom")
    q = a.text_input("Find a book", placeholder="Title, author or ISBN", max_chars=200)
    genre = st.pills("Genre", ["All", *sorted({r["category"] for r in books})],
                     default="All", required=True, label_visibility="collapsed")
    genre = "" if genre == "All" else genre
    available = c.toggle("Available only")
    rows = get("/books/search", q=q, category=genre, available_only=available)
    if not rows:
        st.info("No matching books. Clear the search or include checked-out books.")
        return
    offset = page_number(len(rows), 9, "catalog_page", (q, genre, available))
    for start in range(offset, min(offset + 9, len(rows)), 3):
        for col, book in zip(st.columns(3), rows[start:start+3]):
            uid = book["book_id"]
            with col.container(border=True, key="volume_"+str(start)+"_"+str(rows.index(book))):
                html(book_card(book))
                html(stock(book))
                st.button("Issue this book",key="lend_"+uid,disabled=state.viewer or not book["available_copies"],
                          on_click=goto,args=("Add Loan","book_id",uid),width="stretch",type="primary")
                st.button("View book", key="view_" + uid, width="stretch",
                          on_click=goto, args=("Catalog", "book_id", uid))


def profile(uid: str) -> None:
    st.button("← All students", on_click=goto, args=("Students",))
    student = get("/students/" + url_id(uid))
    loans = get("/students/" + url_id(uid) + "/loans")
    visible = [r for r in loans if not r["deleted_at"]]
    current = [r for r in visible if r["status"] != "Returned"]
    past = [r for r in visible if r["status"] == "Returned"]
    st.subheader(student["name"])
    st.text(" · ".join(str(v) for v in [uid, student["department"],
                                       f"Year {student['year']}" if student["year"] else "",
                                       student["email"], student["phone"]] if v))
    a, b, c = st.columns(3)
    a.metric("Active loans", len(current), border=True)
    b.metric("Total fines", f"₹{sum(r['fine_amount'] for r in visible):.2f}", border=True)
    owed = sum(r["fine_amount"] for r in visible if not r["fine_paid"])
    c.metric("Outstanding", f"₹{owed:.2f}", border=True)
    with st.container(horizontal=True):
        st.button("Issue a book", disabled=state.viewer, on_click=goto, args=("Add Loan", "student_id", uid), type="primary")
        if not state.viewer and st.button("Edit student"):
            student_editor(student)
        if not state.viewer and st.button("Remove student"):
            remove(student, False)
    queue = get("/reservations", student_id=uid)
    if queue:
        st.subheader("Reservations")
        waiting(queue)
    st.subheader("Current loans")
    history(current, False)
    st.subheader("Reading history · returned books")
    history(past, False)


def students() -> None:
    if state.get("jump"):
        profile(state.jump[2])
        return
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Students", width="stretch")
        if not state.viewer and st.button("Add student", type="primary"):
            student_editor()
    q = st.text_input("Find a student", placeholder="Name, ID or department", max_chars=200)
    rows = get("/students", q=q)
    if not rows:
        st.info("Try a shorter name or another department." if q else "Add a student to start a reading history.")
        return
    offset = page_number(len(rows), 12, "students_page", q)
    for r in rows[offset:offset+12]:
        uid = r["student_id"]
        a, b = st.columns([4, 1], vertical_alignment="center")
        with a:
            html(f"""<div class="person"><i>{safe(r['name'][0].upper())}</i><div><b>{safe(r['name'])}</b>
            <div class="muted">{safe(uid)} · {safe(r['department'])}</div></div></div>""")
        b.button("Profile", key="profile_" + uid, on_click=goto, args=("Students", "student_id", uid))
