"""Library circulation workspace. All data flows through api_client."""
from datetime import date, timedelta
from html import escape as esc
from pathlib import Path
import altair as alt
import streamlit as st
from api_client import read, request, write

st.set_page_config(page_title="Library Book Issue Tracker", page_icon="📚", layout="wide")
st.markdown("<style>" + Path(__file__).with_name("style.css").read_text(encoding="utf8") +
            "</style>", unsafe_allow_html=True)
state = st.session_state
state.setdefault("revision", 0)
today = date.today()
statuses = ["Issued", "Returned", "Overdue"]
colors = ["#4687ed", "#16ac81", "#e65c74"]
tabs = ["Dashboard", "Register", "Add Loan", "Insights"]


def html(content: str) -> None:
    """Render trusted markup with escaped record values."""
    st.markdown(content, unsafe_allow_html=True)


def badge(status: str) -> str:
    return f'<span class="pill {status}">{status}</span>'


def reset() -> None:
    """Clear search controls, including an unfinished date range."""
    for k in ("query", "status", "range", "page"):
        state.pop(k, None)


def navigate(tab: str) -> None:
    state.section = tab


def empty() -> None:
    if filters:
        st.info("🔎 No loans match these filters. Try a shorter name or a wider date range.")
        st.button("Clear filters", on_click=reset, key="empty_clear")
    else:
        st.info("📚 Your first loan starts here. Add a book to bring the dashboard to life.")
        st.button("Add your first loan", on_click=navigate, args=("Add Loan",))


def cards(data: dict) -> None:
    """Show the same four counts in both themes."""
    for col, name, tone, icon in zip(st.columns(4), ["Total", *statuses],
                                    ["#9080f9", *colors], ["▤", "↗", "✓", "◷"]):
        value = data["total"] if name == "Total" else data["counts"][name]
        with col:
            html(f'<div class="kpi" style="--tone:{tone}"><i>{icon}</i>{name}<b>{value:,}</b></div>')


def charts(data: dict) -> None:
    """Display accessible labels and exact numbers in chart tooltips."""
    left, right = st.columns([2, 3])
    with left.container(border=True):
        st.subheader("Loan status")
        values = [dict(status=k, loans=v) for k,v in data["counts"].items()]
        donut = alt.Chart(alt.Data(values=values)).mark_arc(innerRadius=40, cornerRadius=4).encode(
            theta="loans:Q", color=alt.Color("status:N", scale=alt.Scale(domain=statuses, range=colors),
            legend=alt.Legend(orient="bottom", title=None)), tooltip=["status:N","loans:Q"])
        st.altair_chart(donut.properties(height=220), width="stretch")
    with right.container(border=True):
        st.subheader("Most issued · Top 5")
        bars = alt.Chart(alt.Data(values=data["top_titles"])).mark_bar(
            color="#8473e4", cornerRadiusEnd=5, size=23).encode(
            y=alt.Y("title:N", sort="-x", title=None, axis=alt.Axis(labelLimit=160)),
            x=alt.X("loans:Q", title="Issues", axis=alt.Axis(tickMinStep=1)),
            tooltip=["title:N","loans:Q"])
        st.altair_chart(bars.properties(height=220), width="stretch")


def printable(data: dict) -> str:
    """Standalone HTML summary for browser printing or Save as PDF."""
    body = "".join(f"<tr><td>{esc(t['title'])}</td><td>{t['loans']}</td></tr>"
                   for t in data["top_titles"])
    counts = " · ".join(f"{k} {v}" for k,v in data["counts"].items())
    return f"""<!doctype html><meta charset="utf-8"><title>Loan summary</title>
    <style>body{{font:16px system-ui;margin:8%;color:#232045}}table{{width:100%}}
    td,th{{text-align:left;border-bottom:1px solid #ccc;padding:10px}}
    @media print{{button{{display:none}}}}</style><button onclick="print()">Print</button>
    <h1>Library Book Issue Tracker</h1>{today} · {esc(str(filters)) if filters else 'All loans'}
    <h2>{data['total']} issues</h2>{counts}<p>Estimated fees ₹{data['fees']:.2f}</p>
    <h2>Top titles</h2><table><tr><th>Title</th><th>Issues</th></tr>{body}</table>"""


def dashboard(data: dict) -> None:
    cards(data)
    if not data["total"]:
        empty()
        return
    left, right = st.columns([2, 3])
    with left:
        top = data["top_titles"][0]
        html(f"""<div class="spot"><small>★ &nbsp; MOST ISSUED</small>
        <strong>{esc(top['title'])}</strong>{top['loans']} issues · {len(data['leaders'])} titles at the top</div>""")
        if len(data["leaders"]) > 1:
            with st.expander("All tied titles"):
                st.text(" · ".join(data["leaders"]))
    with right.container(border=True):
        st.subheader("Due soon · next 3 days")
        if not data["due_soon"]:
            st.caption("Nothing is due today or in the next three days.")
        for r in data["due_soon"][:4]:
            html(f"<b>{esc(r['book_title'])}</b> · {esc(r['student_name'])} · {r['due_date']}")
        if len(data["due_soon"]) > 4:
            with st.expander("All upcoming loans"):
                st.dataframe([{k:r[k] for k in ("student_name","book_title","due_date")}
                              for r in data["due_soon"]], hide_index=True)
    charts(data)


def editor(row: dict | None = None) -> None:
    """Keep date controls reactive so a changed issue date suggests a new due date."""
    r = row or {}
    key = f"loan_{r.get('issue_id',0)}_{state.revision}"
    st.subheader("Edit loan" if r else "Issue a book")
    a, b = st.columns(2)
    name = a.text_input("Student name", r.get("student_name",""), max_chars=100, key=key+"name")
    title = b.text_input("Book title", r.get("book_title",""), max_chars=200, key=key+"title")
    sid = a.text_input("Student ID · optional", r.get("student_id") or "", key=key+"sid")
    bid = b.text_input("Book ID / ISBN · optional", r.get("book_id") or "", key=key+"bid")
    st.caption("IDs start with a letter or digit. Use up to 40 letters, digits, dots, slashes, hyphens or underscores.")
    a, b = st.columns(2)
    day = a.date_input("Issue date", date.fromisoformat(r["issue_date"]) if r else today,
                       min_value=date.min, max_value=today, key=key+"day")
    if not day:
        st.warning("Choose an issue date.")
        return
    due = date.fromisoformat(r["due_date"]) if r and str(day)==r["issue_date"] else day+timedelta(days=policy["loan_days"])
    deadline = b.date_input("Due date", due, min_value=day, max_value=date.max, key=key+str(day))
    modes = ["Automatic", "Issued", "Overdue", "Returned"]
    mode = r["status"] if r and (r["manual"] or r["status"]=="Returned" or (r["status"]=="Overdue" and due >= today)) else "Automatic"
    choice = st.radio("Status", modes, index=modes.index(mode), horizontal=True, key=key+"status")
    st.caption("Automatic changes an open loan to Overdue the day after its due date. Choose Issued to override.")
    if st.button("Save changes" if r else "Save loan", type="primary"):
        if not name.strip() or not title.strip() or not deadline:
            st.error("Enter a name, book title and due date.")
            return
        payload = dict(student_name=name, book_title=title, student_id=sid.strip() or None,
                       book_id=bid.strip() or None, issue_date=str(day), due_date=str(deadline),
                       status="Issued" if choice=="Automatic" else choice,
                       manual=choice in ("Issued","Overdue"))
        write("PUT" if r else "POST", f"/issues/{r['issue_id']}" if r else "/issues",
              payload, "Loan updated" if r else "Loan added")


@st.dialog("Loan details", width="large")
def detail(r: dict) -> None:
    """View return metadata, edit, or return a single loan."""
    uid = r["issue_id"]
    html(f"<b>#{uid}</b> &nbsp; {badge(r['status'])} · {r['days_overdue']} days overdue · ₹{r['late_fee']:.2f}")
    if r["return_date"]:
        st.caption("Returned " + r["return_date"])
    if r["status"] != "Returned" and st.button("Mark as returned"):
        write("POST", f"/issues/{uid}/return", {}, "Book returned")
    editor(r)


@st.dialog("Move to Recently deleted?")
def confirm(ids: list[int]) -> None:
    st.write("Selected loan IDs", ids)
    st.caption("You can restore these loans from the Register.")
    if st.button("Confirm deletion", type="primary"):
        write("POST", "/bulk", dict(action="delete", ids=ids), "Moved to Recently deleted")


def register() -> None:
    """Paginate at the API and scope selection to the visible records."""
    deleted = st.radio("View", ["Active register","Recently deleted"], horizontal=True)=="Recently deleted"
    a,b,c = st.columns([2,2,1])
    sort = a.selectbox("Sort by", policy["fields"], index=5, format_func=lambda s:s.replace("_"," ").title())
    order = b.selectbox("Order", ["desc","asc"], format_func=lambda s:{"desc":"Descending","asc":"Ascending"}[s])
    size = c.selectbox("Rows", [5,10,25,50], index=1)
    params = dict(filters, deleted=deleted, sort=sort, order=order)
    if state.get("scope") != (params,size):
        state.scope = (params,size)
        state.page = 1
    page = state.get("page",1)
    rows,total = read("/issues", dict(params,limit=size,offset=(page-1)*size))
    pages = max(1,(total+size-1)//size)
    if page > pages:
        state.page = pages
        st.rerun()
    if not total:
        if deleted:
            st.info("No deleted loans in this selection.")
            st.button("Clear filters", on_click=reset, key="bin_clear")
        else:
            empty()
        return
    a,b,c = st.columns(3, vertical_alignment="bottom")
    a.number_input(f"Page of {pages} · {total} loans",1,pages,key="page")
    b.download_button("Download CSV",read("/issues/export",params)[0],"loans.csv","text/csv")
    if not deleted:
        c.download_button("Printable summary",printable(read("/stats",filters)[0]),"summary.html","text/html")
    st.caption("Select rows on this page for bulk actions. Open a loan to edit or return it.")
    ids = []
    for r in rows:
        uid = r["issue_id"]
        a,b,c,d,e = st.columns([.55,3.5,2.4,1.9,1.2],vertical_alignment="center")
        if a.checkbox(f"Select {uid}",key=f"pick{state.revision}_{uid}",label_visibility="collapsed"):
            ids.append(uid)
        with b:
            html(f"""<div class="record"><b>{esc(r['book_title'])}</b> · #{uid}<br>
            {esc(r['student_name'])}<br><small>{esc(r['student_id'] or '')} {esc(r['book_id'] or '')}</small></div>""")
        c.caption(f"Issued {r['issue_date']}  \nDue {r['due_date']}")
        with d:
            html(badge(r["status"]))
            if r["status"]=="Overdue":
                st.caption(f"{r['days_overdue']} days · ₹{r['late_fee']:.2f}")
            if deleted:
                st.caption(r["deleted_at"][:10])
        if deleted:
            if e.button("Restore",key=f"restore{uid}"):
                write("POST",f"/issues/{uid}/restore",{},"Loan restored")
        elif e.button("Open",key=f"open{uid}"):
            detail(r)
        st.divider()
    a,b = st.columns(2)
    if not deleted and a.button("Mark selected returned", disabled=not ids):
        write("POST","/bulk",dict(action="return",ids=ids),"Loans returned")
    if b.button("Restore selected" if deleted else "Delete selected", disabled=not ids):
        if deleted:
            write("POST","/bulk",dict(action="restore",ids=ids),"Loans restored")
        else:
            confirm(ids)


def insights(data: dict) -> None:
    st.subheader("Loans by issue date")
    if data["daily"]:
        area = alt.Chart(alt.Data(values=data["daily"])).mark_area(
            color="#8775ed",opacity=.35,line=True,point=True).encode(
            x=alt.X("day:T", title=None), y=alt.Y("loans:Q",title="Loans",axis=alt.Axis(tickMinStep=1)),
            tooltip=["day:T","loans:Q"])
        st.altair_chart(area.properties(height=235),width="stretch")
        st.write(f"Estimated outstanding fees · ₹{data['fees']:.2f}")
        st.download_button("Printable summary", printable(data),"summary.html","text/html")
    else:
        empty()
    st.subheader("Activity log")
    st.caption("All records · newest first · UTC")
    offset = st.number_input("Event page",1,step=1)-1
    events = read("/activity",dict(limit=25,offset=offset*25))[0]
    if events:
        st.dataframe(events,hide_index=True,width="stretch")
    else:
        st.info("No events on this page.")


html(f"""<div class="hero"><div><div class="brand">📚 Library Book Issue Tracker</div>
<span>Follow every loan, from checkout to return.</span></div>
<time>{today:%a · %d %b %Y}</time></div>""")
if "notice" in state:
    st.toast(state.pop("notice"),icon="✅")
policy = request("GET","/health").json()
filters = {}
with st.sidebar:
    st.subheader("Library desk")
    st.success("●  API connected")
    st.caption(f"{policy['loan_days']} day loans · ₹{policy['daily_fee']:.2f} / late day")
    st.divider()
    st.subheader("Filters")
    query = st.text_input("Search", placeholder="Student, title or ID", key="query",max_chars=200)
    status = st.selectbox("Status", ["All", *statuses],key="status")
    period = st.date_input("Issue date range", (), min_value=date.min,max_value=today,key="range")
    st.button("Clear filters",on_click=reset,width="stretch")
    st.caption("Filters apply to the dashboard, register and insights. Activity shows all events.")
    if query.strip():
        filters["q"] = query.strip()
    if status!="All":
        filters["status"] = status
    if period and len(period)==2:
        filters.update(start=str(period[0]),end=str(period[1]))
views = st.tabs(tabs,key="section",on_change="rerun")
with st.spinner("Loading library…"):
    for view, render in zip(views,[dashboard, register, editor, insights]):
        if view.open:
            with view:
                if render in (dashboard,insights):
                    render(read("/stats",filters)[0])
                else:
                    render()
