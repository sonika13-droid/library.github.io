"""Shared visual elements, navigation and safe presentation of API data."""
from datetime import date
from html import escape
from urllib.parse import quote

import streamlit as st

state = st.session_state
STATUSES = ["Issued", "Returned", "Overdue"]
COLORS = ["#4385db", "#16a380", "#e35d6f"]


def url_id(value: str) -> str:
    return quote(value, safe="")


def html(text: str) -> None:
    st.markdown(text, unsafe_allow_html=True)


def safe(value) -> str:
    return escape(str(value if value is not None else ""))


def badge(status: str) -> str:
    tone = status if status in STATUSES else "Lost"
    return f'<span class="pill {tone}">{safe(status)}</span>'


def stock(book: dict) -> str:
    count = book["available_copies"]
    text = f"{count} of {book['total_copies']} available" if count else "Out of stock"
    tone = "Returned" if count else "Overdue"
    return f'<span class="pill {tone}">{text}</span>'


def goto(tab: str, field: str = "", value=None) -> None:
    """Called before the next run, including from dialog buttons."""
    state.section = tab
    state.pop("jump", None)
    if field:
        state.jump = (tab, field, value)
    state.pop("quick_error", None)
    if tab == "Add Loan":
        state.pending_loan = {field: value} if field else {}
        state.form_number += 1


def page_number(total: int, size: int, key: str, scope) -> int:
    """Return a zero-based offset, clamped after a search or mutation."""
    pages = max(1, (total + size - 1) // size)
    if pages == 1:
        st.caption(f"{total} record" + ("" if total == 1 else "s"))
        return 0
    if state.get(key + "_scope") != scope or state.get(key, 1) > pages:
        state[key + "_scope"] = scope
        state[key] = 1
    index = st.number_input(f"Page of {pages} · {total} records", 1, pages, key=key)
    return (index - 1) * size


def short_date(value: str) -> str:
    return date.fromisoformat(value[:10]).strftime("%d %b %Y")


def history(rows: list, show_student: bool = True) -> None:
    """Show dates, fine and status without losing soft-delete information."""
    if not rows:
        st.caption("No loans here yet.")
        return
    for row in rows:
        label = row["student_name"] if show_student else row["book_title"]
        end = ("Returned " + short_date(row["return_date"]) if row["return_date"]
               else "Due " + short_date(row["due_date"]))
        flag = " · Deleted" if row["deleted_at"] else ""
        if row.get("condition"):
            flag += " " + badge(row["condition"]) + f" · ₹{row['replacement_cost']:.2f} estimate"
        amount = f"₹{row['fine_amount']:.2f}" + (" paid" if row["fine_paid"] else "")
        html(f"""<div class="line"><div><b>{safe(label)}</b> · #{row['issue_id']}{flag}
        <div class="muted">{short_date(row['issue_date'])} · {end} · {amount}</div></div>
        {badge(row['status'])}</div>""")


def data_grid(columns: list, rows: list) -> None:
    """Scrollable HTML table with consistent status pills and escaped SQL values."""
    head = "".join(f"<th>{safe(c)}</th>" for c in columns)
    body = []
    for row in rows:
        cells = []
        for key, value in zip(columns, row):
            if str(key).lower() == "status" and value in [*STATUSES, "Lost"]:
                display = badge(value)
            else:
                display = safe(value) if value is not None else "—"
            cells.append(f"<td>{display}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    html(f'<div class="grid-wrap" tabindex="0"><table><thead><tr>{head}</tr></thead>'
         f'<tbody>{"".join(body)}</tbody></table></div>')
