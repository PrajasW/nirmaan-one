"""Beneficiary profile: who is this person, and what have they already done with us? (Beneficiary 360°)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402
import re  # noqa: E402

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import (PROGRAM_COLORS, PROGRAM_LABELS, actor, age_from, can, chart, district_names,  # noqa: E402
                    do, page_header, program_chips, programme_path, q, require, require_registry, school_names, setup, style, txt)
from pathways.config import settings  # noqa: E402
from pathways.pipeline import unlink_record  # noqa: E402
from pathways.search import search_people  # noqa: E402

setup("Beneficiary Profile", ":material/person_search:")
page_header("Beneficiary Profile", "Follow each beneficiary through their complete support journey.")
require("profile")
require_registry()
DIST, SCHOOLS = district_names(), school_names()

search_box = ui.panel(st, 'search')
people = q("SELECT * FROM person")
records = q("SELECT s.*, l.nirmaan_id, l.match_score, l.method FROM source_record s JOIN link l USING (source_record_id)")

# "profile_query" / "profile_nid" are plain session keys (other pages set them before
# switching here); the widget has its own key so it is not recreated on every keystroke.
st.session_state.setdefault("profile_query", "")


def _new_search():
    st.session_state["profile_query"] = st.session_state["profile_search"]
    st.session_state.pop("profile_nid", None)   # a new search opens its own best match


query = search_box.text_input("Search by name, phone or Nirmaan ID", value=st.session_state["profile_query"], key="profile_search",
                      on_change=_new_search, placeholder="e.g. Priya, Laxmi Naidu, 98765 43210, NRM-71DF2B",
                      help="Names match across spellings (Lakshmi / Laxmi) and any spelling seen in any sheet.")
hits = search_people(query, people, records)
if query.strip().upper().startswith("NRM-"):
    hits = people[people["nirmaan_id"] == query.strip().upper()].assign(score=1.0)
known = set(people["nirmaan_id"])
selected = st.session_state.get("profile_nid")
if selected is not None and selected not in known:
    st.warning("That person's record has changed since it was opened (rows were merged or unlinked). "
               "Search again to find them.", icon=":material/sync_problem:")
    st.session_state.pop("profile_nid", None)
    selected = None

if not query.strip():
    if selected is None:
        search_box.info("Type a name or phone number above to find a beneficiary.", icon=":material/search:")
        st.stop()
elif hits.empty:
    search_box.info("No one found. Try part of the name, or the last digits of a phone number."
            + (" Showing the profile you had open." if selected is not None else ""))
    if selected is None:
        st.stop()

if not hits.empty:
    view = hits.assign(
        Name=hits["display_name"].fillna("(no name)"), Age=[age_from(b) for b in hits["birth_year"]],
        District=hits["district_id"].map(DIST).fillna("-"),
        Programmes=hits["programs"].map(programme_path),
        Rows=hits["n_records"], ID=hits["nirmaan_id"])
    search_box.caption(f"{len(hits)} match{'es' if len(hits) != 1 else ''}. Select a row to open the profile.")
    # keyed by the query: a row selected in one result list must not carry over to another
    ev = search_box.dataframe(view[["Name", "Age", "District", "Programmes", "Rows", "ID"]], hide_index=True,
                      width="stretch", on_select="rerun", selection_mode="single-row", key=f"hits_{query}")
    rows = [i for i in ev.selection.rows if i < len(hits)]
    if rows:
        selected = hits.iloc[rows[0]]["nirmaan_id"]
        st.session_state["profile_nid"] = selected
    elif selected is None:
        selected = hits.iloc[0]["nirmaan_id"]

if selected is None or selected not in known:
    st.stop()
p = people[people["nirmaan_id"] == selected].iloc[0]
recs = records[records["nirmaan_id"] == selected].sort_values("record_date")
events = q("SELECT * FROM journey_event WHERE nirmaan_id = ? ORDER BY event_id", (selected,))
refs = q("SELECT r.*, u.name AS rule_name FROM referral r JOIN rule u USING (rule_id) "
         "WHERE r.nirmaan_id = ? AND r.active ORDER BY r.due_date", (selected,))

enr = q("SELECT e.*, p.name AS programme, p.program FROM enrollment e JOIN programme p USING (programme_id) "
        "WHERE e.nirmaan_id = ? ORDER BY e.enrolled_on", (selected,))

# ---------------------------------------------------------------- 360 header
with ui.panel(st, "who"):
    left, right = st.columns([3, 2])
    with left:
        ui.html_block('<div class="n1-kicker">BENEFICIARY 360° PROFILE</div>')
        ui.html_block(f'<div class="n1-name">{ui.esc(txt(p["display_name"], "(no name)"))}</div>')
        st.markdown(program_chips(p["programs"]), unsafe_allow_html=True)
        st.caption(f"Nirmaan ID **{p['nirmaan_id']}** · built from {int(p['n_records'])} row(s) in "
                   f"{int(p['n_programs'])} programme sheet(s)")
    with right:
        consent = {"yes": "Consent recorded for cross-programme sharing",
                   "unknown": "Consent not recorded: confirm at next contact",
                   "no": "Declined cross-programme sharing: rows are kept unlinked"}.get(
            p["consent_status"], "Consent not recorded: confirm at next contact")
        icon = {"yes": ":material/verified_user:", "no": ":material/block:"}.get(p["consent_status"],
                                                                                   ":material/help:")
        (st.success if p["consent_status"] == "yes" else st.warning)(consent, icon=icon)
    dob = txt(p["dob"], "")
    ev_dates = pd.to_datetime(events["event_date"]) if len(events) else pd.Series(dtype="datetime64[ns]")
    ui.html_block(ui.tiles([
        ("Age", age_from(p["birth_year"]) + ("" if dob else " (estimated)")),
        ("Gender", {"F": "Female", "M": "Male"}.get(txt(p["gender"]), "Not recorded")),
        ("District", DIST.get(txt(p["district_id"]), "-")),
        ("Village / area", txt(p["village"]).title()),
        ("Latest phone", txt(p["phone"])),
        ("Father / guardian", txt(p["guardian"]).title()),
        ("First met", ev_dates.min().strftime("%d %b %Y") if len(ev_dates) else "-"),
        ("Latest activity", ev_dates.max().strftime("%d %b %Y") if len(ev_dates) else "-"),
    ]))
    phones = txt(p["all_phones"], "")
    if phones and "," in phones:
        st.caption(f"All phone numbers seen across sheets: {phones}")

    # the pathway: which stages has this person reached?
    stages = ["school_adoption", "skilling", "impact_hiring", "alumni"]
    reached, caps = set(), []
    for i, prog in enumerate(stages):
        e = events[events["program"] == prog]
        if len(e):
            reached.add(i)
            yrs = pd.to_datetime(e["event_date"]).dt.year
            caps.append(f"{yrs.min()}" + (f"–{yrs.max()}" if yrs.max() != yrs.min() else ""))
        else:
            caps.append("Not yet")
    current = max(reached) if reached else None
    ui.html_block(ui.stepper([(PROGRAM_LABELS[s_], c, PROGRAM_COLORS[s_]) for s_, c in zip(stages, caps)],
                             reached, current))


def tidy(title: str) -> str:
    """'Joined adopted school in Class 10: MODEL SCHOOL BACHUPALLY' -> '... Model School Bachupally'."""
    return re.sub(r"\b[A-Z]{4,}(?:\s+[A-Z]{2,})*\b", lambda m: m.group(0).title(), str(title))


# ---------------------------------------------------------------- journey
with ui.panel(st, "lanes"):
    ui.h3("Timeline across programmes", "Each lane is one programme; hover a point for details")
    if events.empty:
        st.caption("No dated events in this person's rows.")
    else:
        lanes = [k for k in ["school_adoption", "skilling", "impact_hiring", "alumni"] if k in set(events["program"])]
        symbols = {"enrolled": "circle", "milestone": "circle-open", "completed": "diamond", "dropped": "x",
                   "placed": "star", "follow-up": "circle-open"}
        fig = go.Figure()
        for prog in lanes:
            e = events[events["program"] == prog]
            fig.add_trace(go.Scatter(
                x=pd.to_datetime(e["event_date"]), y=[PROGRAM_LABELS[prog]] * len(e), mode="markers+lines",
                name=PROGRAM_LABELS[prog], line=dict(color=PROGRAM_COLORS[prog], width=2.5),
                marker=dict(size=14, color=PROGRAM_COLORS[prog],
                            symbol=[symbols.get(t, "circle") for t in e["event_type"]],
                            line=dict(width=2, color="#ffffff")),
                customdata=[[tidy(t), et] for t, et in zip(e["title"], e["event_type"])],
                hovertemplate="<b>%{customdata[0]}</b><br>%{x|%d %b %Y} · %{customdata[1]}<extra></extra>"))
        fig.update_yaxes(categoryorder="array", categoryarray=[PROGRAM_LABELS[l] for l in reversed(lanes)])
        style(fig, height=100 + 55 * len(lanes))
        d = pd.to_datetime(events["event_date"])
        end = max(d.max(), pd.Timestamp(settings().as_of))
        fig.update_xaxes(showgrid=True, dtick="M12", tickformat="%Y", tick0=f"{d.min().year}-01-01",
                         range=[d.min() - pd.Timedelta(days=120), end + pd.Timedelta(days=30)])
        fig.update_yaxes(showgrid=False)
        tl = events.assign(Date=pd.to_datetime(events["event_date"]).dt.strftime("%d %b %Y"),
                           Programme=events["program"].map(PROGRAM_LABELS), What=events["title"].map(tidy),
                           Type=events["event_type"], Source=events["source_record_id"])
        chart(fig, tl[["Date", "Programme", "What", "Type", "Source"]], key="timeline")
        st.caption("● enrolled · ○ milestone / follow-up · ◆ completed · ✕ dropped · ★ placed")

c1, c2 = st.columns([2, 1], gap="medium")
with c2:
    for r in refs.itertuples():
        due = f"{pd.Timestamp(r.due_date):%d %b %Y}" if not pd.isna(r.due_date) else ""
        ui.html_block(ui.next_step(r.rule_name, r.reason, txt(r.status, "New"), due, r.owner_team))
    if refs.empty:
        ui.html_block(ui.ok_tile("No next step is due for this person right now"))
with ui.panel(c1, "lifecycle"):
    ui.h3("Journey", "Every enrolment, milestone and exit, oldest first")
    if events.empty:
        st.caption("No dated events in this person's rows.")
    else:
        ui.html_block(ui.timeline([
            {"title": tidy(r.title), "date": pd.Timestamp(r.event_date).strftime("%d %b %Y"),
             "text": f"{PROGRAM_LABELS.get(r.program, r.program)} · {r.event_type.replace('-', ' ')}",
             "color": PROGRAM_COLORS.get(r.program, "#5B91A3")} for r in events.itertuples()]))
with ui.panel(c2, "enrolments"):
    ui.h3("Nirmaan One programmes", "Enrolments made in this app")
    if enr.empty:
        st.caption("Not enrolled in any programme run in Nirmaan One yet.")
    else:
        ui.html_block("".join(
            f"<p style='margin:8px 0;font-size:13px'><b>{ui.esc(r.programme)}</b><br>"
            f"<span class='n1-small'>{ui.esc(PROGRAM_LABELS.get(r.program, r.program))} · enrolled "
            f"{pd.Timestamp(r.enrolled_on):%d %b %Y}</span> {ui.pill(txt(r.status, 'Enrolled'))}</p>"
            for r in enr.itertuples()))

# ---------------------------------------------------------------- linked rows
with ui.panel(st, "rows"):
    ui.h3("Linked programme rows", "Every source row is kept as entered. Pathways only links them, so any link "
          "can be undone.")
    head = st.columns([1.9, 2.0, 1.8, 1.3, 1.8, 1.2])
    for col, h in zip(head, ["Programme", "Where", "Name as entered", "Phone", "How it was linked", ""]):
        col.markdown(f"<span class='n1-small'><b>{h}</b></span>", unsafe_allow_html=True)
    for r in recs.itertuples():
        name = txt(r.f_full_name, "") or f"{txt(r.f_first_name, '')} {txt(r.f_last_name, '')}".strip() or "(no name)"
        how = {"auto": ("Auto-linked" + (f" · {r.match_score:.0%}" if not pd.isna(r.match_score) else ""), "active"),
               "reviewed": ("Confirmed by a person", "info"), "single": ("Only row", "done")}.get(
            r.method, (txt(r.method), "done"))
        where = (f"{r.source_sheet} · row {r.row_ref[1:]}" if r.program != "registration"
                 else f"Registered in Nirmaan One · {r.row_ref}")
        c = st.columns([1.9, 2.0, 1.8, 1.3, 1.8, 1.2], vertical_alignment="center")
        c[0].markdown(program_chips(r.program), unsafe_allow_html=True)
        c[1].markdown(f"<span style='font-size:13px'>{ui.esc(where)}</span>", unsafe_allow_html=True)
        c[2].markdown(f"<span style='font-size:13px'>{ui.esc(name)}</span>", unsafe_allow_html=True)
        c[3].markdown(f"<span style='font-size:13px'>{ui.esc(txt(r.f_phone, '-'))}</span>", unsafe_allow_html=True)
        c[4].markdown(ui.pill(*how), unsafe_allow_html=True)
        if len(recs) > 1 and can("review") and c[5].button(
                "Unlink", key=f"unlink_{r.source_record_id}", icon=":material/link_off:",
                help="Unlink: detach this row; it becomes its own person and is never re-linked to the others "
                     "automatically."):
            do("Unlinking...", unlink_record, r.source_record_id, actor())
    with st.expander("Show the rows exactly as entered"):
        for r in recs.itertuples():
            st.caption(f"{PROGRAM_LABELS.get(r.program, r.program)} · {r.source_sheet} {r.row_ref}")
            st.json(json.loads(r.raw_json), expanded=False)
