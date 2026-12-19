"""Presentation-only helpers. Interpolate escaped text, never executable user content."""
from contextlib import contextmanager
from datetime import date
from html import escape
from pathlib import Path
import zlib

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parents[1] / "assets"


@st.cache_resource
def asset(name: str, version: int) -> str:
    return (ROOT / name).read_text(encoding="utf8")


def source(name: str) -> str:
    return asset(name, (ROOT / name).stat().st_mtime_ns)


def inject_css() -> None:
    state = st.session_state
    with st.sidebar:
        with st.popover("Settings", icon=":material/tune:", width="stretch"):
            mode = st.radio("Theme", ["Auto", "Light", "Dark"], horizontal=True)
            motion = st.radio("Motion", ["Full", "Reduced"], horizontal=True)
            size = st.radio("Font size", ["S", "M", "L"], index=1, horizontal=True)
    state.dark = mode == "Dark" or (mode == "Auto" and st.context.theme.type == "dark")
    theme = "dark" if state.dark else "light"
    marker = f'<span hidden id="room" data-skin="{theme}" data-motion="{motion}" data-size="{size}"></span>'
    st.markdown("<style>" + source("theme.css") + "</style>" + marker, unsafe_allow_html=True)


def inject_motion() -> None:
    components.html("<script>" + source("motion.js") + "</script>", height=0, tab_index=-1)


def kpi_card(label: str, value: float, icon: str, index: int) -> str:
    amount = f"₹{value:.2f}" if index == 4 else str(int(value))
    return f"""<article class="kpi tone{int(index)} reveal"><div class="row">
    {escape(label)}<i aria-hidden="true">{escape(icon)}</i></div>
    <b class="counter" data-value="{float(value)}" aria-label="{amount}">{amount}</b></article>"""


def status_pill(status: str) -> str:
    tone = status if status in ("Issued", "Returned", "Overdue") else "Lost"
    return f'<span class="pill {tone}">{escape(status)}</span>'


def book_card(book: dict) -> str:
    title = book["title"]
    hue = zlib.crc32(title.encode()) % 6
    initials = "".join(word[0] for word in title.split()[:2]).upper()
    return f"""<div class="cover c{hue} reveal"><small>{escape(book['category'])}</small>
    <i aria-hidden="true">{escape(initials)}</i><strong>{escape(title)}</strong>
    <span>{escape(book['author'] or 'Author unlisted')}</span></div>"""


def hero() -> None:
    from ui.common import goto, state
    with st.container(key="reading_room"):
        words = " ".join(f"<span>{word}</span>" for word in "Library Book Issue Tracker".split())
        st.markdown(f"""<div class="hero"><time>{date.today():%A · %d %B %Y}</time>
<h1>{words}</h1><p>Find a book, issue a loan and keep track of returns.</p>{source("shelf.svg").replace(chr(10),"")}</div>""", unsafe_allow_html=True)
        with st.container(horizontal=True):
            st.button("Issue a book", key="issue_now", type="primary", disabled=state.viewer,
                      on_click=goto, args=("Add Loan",), icon=":material/add:")
            st.button("Browse catalog", key="browse", on_click=goto, args=("Catalog",),
                      icon=":material/arrow_forward:", icon_position="right")


def empty_state(message: str) -> None:
    st.markdown(f"""<div class="empty"><svg viewBox="0 0 86 48" aria-hidden="true">
    <path d="M43 42Q25 29 3 35V6Q25 0 43 13Q61 0 83 6V35Q61 29 43 42V13" fill="none"
    stroke="currentColor" stroke-width="3"/><path d="M43 42Q47 15 69 10V32Z" fill="currentColor"/>
    </svg><p>{escape(message)}</p></div>""", unsafe_allow_html=True)


@contextmanager
def skeleton():
    slot = st.empty()
    slot.markdown('<div class="loading" role="status"><i></i> Opening the register…</div>', unsafe_allow_html=True)
    try:
        yield
    finally:
        slot.empty()


def ring(row: dict) -> str:
    start, due = (date.fromisoformat(row[k]) for k in ("issue_date","due_date"))
    progress = min(100, max(0, round(100*(date.today()-start).days/max(1,(due-start).days))))
    return f'<svg class="ring" aria-hidden="true" viewBox="0 0 36 36"><circle cx="18" cy="18" r="15"/><circle cx="18" cy="18" r="15" pathLength="100" stroke-dasharray="{progress} 100"/></svg>'
