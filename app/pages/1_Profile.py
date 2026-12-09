"""Beneficiary profile: who is this person, and what have they already done with us?"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from common import (PROGRAM_COLORS, PROGRAM_LABELS, actor, age_from, can, chart, district_names,  # noqa: E402
                    do, program_chips, q, require, require_registry, school_names, setup, style, txt)
from pathways.pipeline import unlink_record  # noqa: E402
from pathways.search import search_people  # noqa: E402

setup("Profile", ":material/person_search:")
require("profile")
require_registry()
DIST, SCHOOLS = district_names(), school_names()

st.title("Find a person")
people = q("SELECT * FROM person")
records = q("SELECT s.*, l.nirmaan_id, l.match_score, l.method FROM source_record s JOIN link l USING (source_record_id)")

# "profile_query" / "profile_nid" are plain session keys (other pages set them before
# switching here); the widget has its own key so it is not recreated on every keystroke.
st.session_state.setdefault("profile_query", "")


def _new_search():
    st.session_state["profile_query"] = st.session_state["profile_search"]
    st.session_state.pop("profile_nid", None)   # a new search opens its own best match


query = st.text_input("Search by name or phone", value=st.session_state["profile_query"], key="profile_search",
                      on_change=_new_search, placeholder="e.g. Priya, Laxmi Naidu, 98765 43210",
                      help="Names match across spellings (Lakshmi / Laxmi) and any spelling seen in any sheet.")
hits = search_people(query, people, records)
known = set(people["nirmaan_id"])
selected = st.session_state.get("profile_nid")
if selected is not None and selected not in known:
    st.warning("That person's record has changed since it was opened (rows were merged or unlinked). "
               "Search again to find them.", icon=":material/sync_problem:")
    st.session_state.pop("profile_nid", None)
    selected = None

if not query.strip():
    if selected is None:
        st.info("Type a name or phone number above to find a beneficiary.", icon=":material/search:")
        st.stop()
elif hits.empty:
    st.info("No one found. Try part of the name, or the last digits of a phone number."
            + (" Showing the profile you had open." if selected is not None else ""))
    if selected is None:
        st.stop()

if not hits.empty:
    view = hits.assign(
        Name=hits["display_name"].fillna("(no name)"), Age=[age_from(b) for b in hits["birth_year"]],
        District=hits["district_id"].map(DIST).fillna("-"),
        Programs=hits["programs"].str.replace("school_adoption", "School").str.replace("skilling", "Skilling")
        .str.replace("impact_hiring", "Hiring").str.replace(",", " → "),
        Rows=hits["n_records"], ID=hits["nirmaan_id"])
    st.caption(f"{len(hits)} match{'es' if len(hits) != 1 else ''}. Select a row to open the profile.")
    # keyed by the query: a row selected in one result list must not carry over to another
    ev = st.dataframe(view[["Name", "Age", "District", "Programs", "Rows", "ID"]], hide_index=True,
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

st.divider()
left, right = st.columns([3, 2])
with left:
    st.subheader(txt(p["display_name"], "(no name)"))
    st.markdown(program_chips(p["programs"]), unsafe_allow_html=True)
    st.caption(f"Nirmaan ID **{p['nirmaan_id']}** · built from {int(p['n_records'])} row(s) in "
               f"{int(p['n_programs'])} program sheet(s)")
with right:
    consent = {"yes": "Consent recorded for cross-program sharing",
               "unknown": "Consent not recorded: confirm at next contact",
               "no": "Declined cross-program sharing: rows are kept unlinked"}.get(
        p["consent_status"], "Consent not recorded: confirm at next contact")
    icon = {"yes": ":material/verified_user:", "no": ":material/block:"}.get(p["consent_status"], ":material/help:")
    (st.success if p["consent_status"] == "yes" else st.warning)(consent, icon=icon)

c = st.columns(5)
dob = txt(p["dob"], "")
c[0].metric("Age", age_from(p["birth_year"]), help=f"DOB {dob}" if dob else "Estimated from age or class; no DOB on record")
c[1].metric("Gender", {"F": "Female", "M": "Male"}.get(txt(p["gender"]), "-"))
c[2].metric("District", DIST.get(txt(p["district_id"]), "-"))
phones = txt(p["all_phones"], "")
c[3].metric("Latest phone", txt(p["phone"]), help=f"All numbers seen: {phones}" if phones else None)
c[4].metric("Father / guardian", txt(p["guardian"]).title())

# ---- referrals
if len(refs):
    for r in refs.itertuples():
        due = f" · due {pd.Timestamp(r.due_date):%d %b %Y}" if not pd.isna(r.due_date) else ""
        st.info(f"**Next step: {r.rule_name}** · {r.reason}. Owner: {r.owner_team} · status **{txt(r.status, 'New')}**"
                f"{due}", icon=":material/assignment_ind:")

# ---- timeline
st.subheader("Journey")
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
            name=PROGRAM_LABELS[prog], line=dict(color=PROGRAM_COLORS[prog], width=2),
            marker=dict(size=13, color=PROGRAM_COLORS[prog], symbol=[symbols.get(t, "circle") for t in e["event_type"]],
                        line=dict(width=2, color="#ffffff")),
            customdata=e[["title", "event_type"]].values,
            hovertemplate="<b>%{customdata[0]}</b><br>%{x|%d %b %Y} · %{customdata[1]}<extra></extra>"))
    fig.update_yaxes(categoryorder="array", categoryarray=[PROGRAM_LABELS[l] for l in reversed(lanes)])
    style(fig, height=90 + 60 * len(lanes))
    fig.update_xaxes(showgrid=True)
    fig.update_yaxes(showgrid=False)
    chart(fig, key="timeline")
    st.caption("● enrolled · ○ milestone / follow-up · ◆ completed · ✕ dropped · ★ placed")
    tl = events.assign(Date=pd.to_datetime(events["event_date"]).dt.strftime("%d %b %Y"),
                       Program=events["program"].map(PROGRAM_LABELS), What=events["title"],
                       Type=events["event_type"], Source=events["source_record_id"])
    st.dataframe(tl[["Date", "Program", "What", "Type", "Source"]], hide_index=True, width="stretch")

# ---- linked rows
st.subheader("Linked program rows")
st.caption("Every source row is kept as entered. Pathways only links them, so any link can be undone.")
for r in recs.itertuples():
    raw = json.loads(r.raw_json)
    name = txt(r.f_full_name, "") or f"{txt(r.f_first_name, '')} {txt(r.f_last_name, '')}".strip() or "(no name)"
    score = f" (match probability {r.match_score:.3f})" if not pd.isna(r.match_score) else ""
    how = {"auto": f"auto-linked{score}", "reviewed": "linked by a reviewer",
           "single": "only row for this person"}.get(r.method, txt(r.method))
    with st.container(border=True):
        a, b = st.columns([5, 1])
        a.markdown(f"**{PROGRAM_LABELS.get(r.program, r.program)}** · `{r.source_sheet}` row {r.row_ref[1:]} · "
                   f"*{name}* · {txt(r.f_phone, 'no phone')} · {how}")
        with a.expander("Row as entered"):
            st.json(raw, expanded=False)
        if len(recs) > 1 and can("review") and b.button("Unlink", key=f"unlink_{r.source_record_id}", icon=":material/link_off:",
                                      help="Detach this row: it becomes its own person and is never "
                                           "re-linked to the others automatically."):
            do("Unlinking...", unlink_record, r.source_record_id, actor())
