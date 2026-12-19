"""Dashboard, charts and printable circulation reports."""
from collections import Counter
from datetime import date, timedelta

import altair as alt
import streamlit as st

from ui.theme import kpi_card, ring, empty_state
from api_client import get
from ui.common import COLORS, STATUSES, goto, html, safe, short_date, state


def printable(data: dict) -> str:
    titles = "".join(f"<tr><td>{safe(t['title'])}</td><td>{t['loans']}</td></tr>"
                     for t in data["top_titles"])
    counts = " · ".join(f"{safe(k)} {v}" for k, v in data["counts"].items())
    return f"""<!doctype html><meta charset="utf-8"><title>Loan summary</title>
    <style>body{{font:16px system-ui;margin:8%;color:#3b2a20}}table{{width:100%}}
    td,th{{text-align:left;border-bottom:1px solid #d9c7a3;padding:10px}}
    @media print{{button{{display:none}}}}</style><button onclick="print()">Print</button>
    <h1>Library Book Issue Tracker</h1>{date.today()} · {safe(state.filters or 'All loans')}
    <h2>{data['total']} issues</h2>{counts}<p>Fines owed ₹{data['fines_owed']:.2f}</p>
    <h2>Top titles</h2><table><tr><th>Title</th><th>Issues</th></tr>{titles}</table>"""


def clear() -> None:
    state.loan_search, state.loan_status, state.loan_dates = "", "All", ()


def empty() -> None:
    if state.filters:
        empty_state("No loans match this selection. Try a wider date range.")
        st.button("Show all loans", on_click=clear)
    else:
        empty_state("Your register is empty. Add a book and a student to start lending.")
        st.button("Browse catalog", on_click=goto, args=("Catalog",), type="primary")


def cards(data: dict) -> None:
    values = [data["total"], *(data["counts"][s] for s in STATUSES), data["fines_owed"]]
    tiles = [kpi_card(k, values[i], icon, i) for i,(k,icon) in enumerate(zip(
        ["Total", *STATUSES, "Fines owed"], ["▤","↗","✓","!","₹"]))]
    html('<div class="kpis">' + "".join(tiles) + '</div>')


def show_chart(chart, height=225) -> None:
    ink = "#efe5d2" if state.dark else "#3b2a20"
    grid = "#594035" if state.dark else "#d9c7a3"
    themed = (chart.properties(height=height,background="transparent").configure_view(stroke=None)
              .configure_axis(labelFont="DM Sans",titleFont="DM Sans",labelColor=ink,titleColor=ink,
                              gridColor=grid,domainColor=grid,tickColor=grid)
              .configure_legend(labelColor=ink,labelFont="DM Sans",titleColor=ink))
    st.altair_chart(themed, width="stretch",theme=None)


def bars(values: list, tone: str) -> None:
    chart = alt.Chart(alt.Data(values=values)).mark_bar(
        cornerRadiusEnd=5, color=tone, size=20).encode(
        y=alt.Y("name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=155)),
        x=alt.X("loans:Q", title="Loans", axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip("name:N", title="Group"), alt.Tooltip("loans:Q", title="Loans")])
    show_chart(chart, max(215, len(values) * 30))


def distribution(data: dict) -> None:
    a, b = st.columns([2, 3])
    with a.container(border=True):
        st.subheader("Loan status")
        values = [dict(status=k, loans=v) for k, v in data["counts"].items()]
        donut = alt.Chart(alt.Data(values=values)).mark_arc(innerRadius=48, cornerRadius=4).encode(
            theta="loans:Q", color=alt.Color("status:N", scale=alt.Scale(domain=STATUSES, range=COLORS),
            legend=alt.Legend(orient="bottom", title=None)), tooltip=["status:N", "loans:Q"])
        show_chart(donut, 215)
    with b.container(border=True):
        st.subheader("Most issued · Top 5")
        bars([dict(name=r["title"], loans=r["loans"]) for r in data["top_titles"]], "#bf623e")
        if len(data["leaders"]) > 1:
            with st.expander("All tied leaders"):
                st.text(" · ".join(data["leaders"]))


def spotlight() -> None:
    """Use the current calendar week independent of sidebar filters."""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    weekly = get("/stats", start=str(monday), end=str(today))
    top = next(iter(weekly["top_titles"]), None)
    title = safe(top["title"]) if top else "A new week awaits"
    description = (f"{top['loans']} loan{'s' if top['loans'] != 1 else ''} since Monday"
                   if top else "No loans since Monday")
    if len(weekly["leaders"]) > 1:
        description += f" · {len(weekly['leaders'])} tied titles"
    html(f"""<div class="spot"><div class="eyebrow">★ &nbsp; BOOK OF THE WEEK</div>
    <strong>{title}</strong><span>{description} · Whole library</span>
    <div class="shelf" aria-hidden="true"><i></i><i></i><i></i><i></i></div></div>""")


def panel(title: str, rows: list, late: bool = False) -> None:
    with st.container(border=True):
        st.subheader(f"{title} · {len(rows)}")
        if not rows:
            st.caption("No overdue loans." if late else "Nothing due today or in the next three days.")
        with st.container(height=238 if len(rows) > 4 else "content", border=False):
            for r in rows:
                note = (f"{r['days_overdue']}d · " + ("Paid" if r["fine_paid"] else f"₹{r['fine_amount']:.2f}")
                        if late else short_date(r["due_date"])[:6])
                html(f"""<div class="line"><div><b>{safe(r['book_title'])}</b>
                <div class="muted">{safe(r['student_name'])}</div></div>
                <span class="pill {'Overdue' if late else 'Issued'}">{'' if late else ring(r)}{note}</span></div>""")


def reminders(rows: list) -> None:
    tomorrow = str(date.today() + timedelta(days=1))
    due = [r for r in rows if r["status"] == "Overdue" or
           (r["status"] == "Issued" and r["due_date"] == tomorrow)]
    with st.expander(f"Reminders · {len(due)} overdue or due tomorrow"):
        if not due:
            st.caption("Nothing needs a reminder in this selection.")
            return
        students = {r["student_id"]: r for r in get("/students")}
        st.caption("Copy and review each message before sending. Nothing is sent automatically.")
        for r in due:
            person = students.get(r["student_id"], {})
            contact = " · ".join(v for v in [person.get("email"), person.get("phone")] if v)
            st.text(r["student_name"] + (" · " + contact if contact else ""))
            timing = ("is overdue" if r["status"] == "Overdue" else "is due tomorrow")
            text = (f"Hello {r['student_name']}, your library book “{r['book_title']}” {timing} "
                    f"(due {short_date(r['due_date'])}). Please return it or contact the library desk.")
            st.code(text, language=None, wrap_lines=True)


def dashboard() -> None:
    data = get("/stats", **state.filters)
    cards(data)
    if not data["total"]:
        empty()
        return
    rows = get("/issues", **state.filters)
    late = sorted([r for r in rows if r["status"] == "Overdue"], key=lambda r: r["due_date"])
    a, b = st.columns([1.15, 1])
    with a:
        spotlight()
    with b.container(border=True):
        st.subheader("Top readers")
        for rank, r in enumerate(data["top_readers"][:3], 1):
            html(f"""<div class="line"><div><span class="rank">0{rank}</span> {safe(r['name'])}</div>
            <span class="reader">{['Gold','Silver','Bronze'][rank-1]} · {r['loans']}</span></div>""")
    a, b = st.columns(2)
    with a:
        panel("Due soon", data["due_soon"])
    with b:
        panel("Overdue now", late, True)
    reports = [r for r in rows if r.get("condition")]
    if reports:
        with st.expander(f"Lost or damaged · {len(reports)} open reports"):
            for r in reports:
                st.text(f"{r['condition']} · {r['book_title']} · {r['student_name']} · ₹{r['replacement_cost']:.2f}")
                st.button("Review loan", key=f"incident_{r['issue_id']}", on_click=goto,
                          args=("Register", "issue_id", r["issue_id"]))
    reminders([r for r in rows if not r.get("condition")])
    distribution(data)


def insights() -> None:
    data = get("/stats", **state.filters)
    if not data["total"]:
        empty()
        return
    duration = data["average_loan_duration"]
    a, b, c = st.columns(3)
    a.metric("Overdue · active loans", f"{data['overdue_rate']}%", border=True)
    b.metric("Average loan duration", f"{duration:g} days" if duration is not None else "—", border=True)
    c.metric("Never borrowed · library", len(data["never_borrowed"]), border=True)
    with st.container(border=True):
        st.subheader("Borrowing over time")
        unit = st.radio("Interval", ["Day", "Week"], index=1, horizontal=True)
        counts, heat = Counter(), Counter()
        for item in data["daily"]:
            d = date.fromisoformat(item["day"])
            heat[d.strftime("%Y-%m"), d.strftime("%a")] += item["loans"]
            key = d if unit == "Day" else d - timedelta(days=d.weekday())
            counts[str(key)] += item["loans"]
        # Insert the first and last zero in each gap. A straight line between
        # these anchors also represents long gaps without allocating years of rows.
        step = timedelta(days=1 if unit == "Day" else 7)
        dates = sorted(date.fromisoformat(key) for key in counts)
        for d1, d2 in zip(dates, dates[1:]):
            if d2 - d1 > step:
                counts[str(d1 + step)] = counts[str(d2 - step)] = 0
        values = [dict(day=k, loans=v) for k, v in sorted(counts.items())]
        area = alt.Chart(alt.Data(values=values)).mark_area(
            color="#b45632", opacity=.35, line=True, point=len(values)<60).encode(
            x=alt.X("day:T", title="Issue date" if unit == "Day" else "Week beginning Monday"),
            y=alt.Y("loans:Q", title="Loans", axis=alt.Axis(tickMinStep=1)),
            tooltip=["day:T", "loans:Q"])
        show_chart(area)
    a, b = st.columns(2)
    for col, title, key, tone in [(a, "Loans by genre", "genres", "#b45632"),
                                  (b, "Loans by department", "departments", "#77834b")]:
        with col.container(border=True):
            st.subheader(title)
            bars([dict(name=k, loans=v) for k, v in data[key].items()], tone)
    with st.container(border=True):
        st.subheader("Borrowing by weekday and month")
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        values = [dict(month=m, weekday=d, loans=heat[m, d]) for m in sorted({m for m, _ in heat}) for d in days]
        chart = alt.Chart(alt.Data(values=values)).mark_rect(cornerRadius=4).encode(
            x=alt.X("month:O", title=None, axis=alt.Axis(labelAngle=-40)),
            y=alt.Y("weekday:N", sort=days, title=None),
            color=alt.Color("loans:Q", scale=alt.Scale(range=["#ebdfc6", "#933923"])),
            tooltip=["weekday:N", "month:O", "loans:Q"])
        show_chart(chart)
    distribution(data)
    st.download_button("Printable summary", printable(data), "summary.html", "text/html", on_click="ignore")
