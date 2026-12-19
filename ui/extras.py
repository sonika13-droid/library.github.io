"""Optional desk controls, offline labels and availability tools."""
from io import BytesIO
import os

import qrcode
import streamlit as st

from api_client import get, write
from ui.common import badge, goto, html, safe, state


def desk_mode() -> None:
    """A local UI guard against accidental edits. The API remains unauthenticated."""
    pin = os.environ.get("LIBRARY_PIN", "")
    if pin:
        state.setdefault("viewer", True)
        if state.viewer:
            with st.expander("Viewer · unlock editing"):
                with st.form("unlock", clear_on_submit=True):
                    value = st.text_input("Librarian PIN", type="password")
                    if st.form_submit_button("Unlock"):
                        if value == pin:
                            state.viewer = False
                            st.rerun()
                        st.error("Incorrect PIN.")
        elif st.button("Switch to Viewer"):
            state.viewer = True
            state.pop("snapshot", None)
            st.rerun()
    else:
        state.viewer = st.toggle("Viewer mode", help="Prevent accidental edits in this browser session.")
    if state.viewer:
        st.caption("Read-only desk. The local API is still accessible.")


@st.cache_data(max_entries=128, show_spinner=False)
def label_png(uid: str) -> bytes:
    """A scanner can paste the encoded ID directly into Search library."""
    image = qrcode.make(uid)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def prefill(book: str, student: str) -> None:
    goto("Add Loan")
    state.pending_loan = {"book_id":book,"student_id":student}


def waiting(rows: list) -> None:
    for r in rows:
        key = str(r["reservation_id"])
        status = "Ready" if r["ready"] else f"Waiting · {r['position']}"
        html(f"""<div class="line"><div><b>{safe(r['name'])}</b> · {safe(r['title'])}
        <div class="muted">{safe(r['student_id'])} · {safe(r['book_id'])}</div></div>
        <span class="pill {'Returned' if r['ready'] else 'Issued'}">{status}</span></div>""")
        if not state.viewer:
            with st.container(horizontal=True):
                if r["ready"]:
                    st.button("Issue reserved copy", key="reserve_"+key, on_click=prefill,
                              args=(r["book_id"],r["student_id"]))
                if st.button("Cancel reservation", key="cancel_"+key):
                    write("DELETE", "/reservations/"+key, None, "Reservation cancelled")


def book_tools(book: dict) -> None:
    uid = book["book_id"]
    with st.expander("QR label"):
        png = label_png(uid)
        st.image(png, width=170)
        st.caption("Scan this label to enter the book ID in the search box.")
        st.download_button("Download QR code", png, "book-"+uid.replace("/", "-")+".png",
                           "image/png", on_click="ignore")
    queue = get("/reservations", book_id=uid)
    if queue or not book["available_copies"]:
        st.subheader("Waitlist")
        waiting(queue)
        if not state.viewer and len(queue) >= book["available_copies"]:
            people = {r["student_id"]: r["name"] for r in get("/students")}
            choice = st.selectbox("Reserve for", list(people), index=None,
                                  format_func=lambda k: f"{people[k]} · {k}")
            if st.button("Join waitlist", disabled=not choice):
                write("POST", "/reservations", dict(book_id=uid, student_id=choice), "Added to waitlist")


@st.dialog("Copy condition")
def incident(row: dict) -> None:
    st.text(f"{row['book_title']} · {row['student_name']}")
    st.caption("The copy stays checked out until recovered or repaired. The estimate is separate from late fees.")
    current = row.get("condition")
    options = ["Lost", "Damaged"]
    kind = st.radio("Condition", options, index=options.index(current) if current else 0, horizontal=True)
    cost = st.number_input("Replacement estimate (₹)", 0.0, 1_000_000.0,
                           value=float(row["replacement_cost"]), step=50.0)
    path = f"/issues/{row['issue_id']}/condition"
    if st.button("Save report", type="primary"):
        write("POST", path, dict(condition=kind, replacement_cost=cost), "Copy report recorded")
    if current and st.button("Mark recovered or repaired"):
        write("POST", path, dict(condition="Recovered"), "Report cleared. Return the copy when received.")


def copy_status(row: dict) -> None:
    if row.get("condition"):
        html(badge(row["condition"]) + f" · ₹{row['replacement_cost']:.2f} estimate")
