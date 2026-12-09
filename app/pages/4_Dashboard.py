"""Impact dashboard for leadership, funders and M&E. Aggregates only, no personal data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from common import (INK_2, MUTED, ORDINAL_BLUE, PROGRAM_COLORS, PROGRAM_LABELS, chart,  # noqa: E402
                    district_names, q, require, require_registry, setup, style)
from pathways.config import settings  # noqa: E402
from pathways.metrics import program_reach, school_funnel, transition_stats  # noqa: E402

setup("Dashboard", ":material/monitoring:")
require("dashboard")
run = require_registry()
s = settings()
DIST = district_names()

st.title("Impact dashboard")
st.caption("Counts come from synthetic demo data and are placeholders until real sheets are used. "
           "No names or contact details appear on this page.")

people = q("SELECT * FROM person")
events = q("SELECT * FROM journey_event")
records = q("SELECT source_record_id, program FROM source_record")
links = q("SELECT source_record_id, nirmaan_id FROM link")
refs = q("SELECT * FROM referral")

# ---- one filter row scoping every chart
districts = st.multiselect("District", sorted(DIST, key=DIST.get), format_func=DIST.get,
                           placeholder="All districts")
if districts:
    people = people[people["district_id"].isin(districts)]
ids = set(people["nirmaan_id"])
events = events[events["nirmaan_id"].isin(ids)]
links = links[links["nirmaan_id"].isin(ids)]
records = records[records["source_record_id"].isin(set(links["source_record_id"]))]
refs = refs[refs["nirmaan_id"].isin(ids)]

# Small-group protection: a filtered view of a handful of people can identify them.
MIN_GROUP = 10
if districts and len(people) < MIN_GROUP:
    st.metric("Unique people reached", "<10" if len(people) else "0")
    st.info(f"Fewer than {MIN_GROUP} people match this filter, so the breakdown is hidden to avoid identifying "
            "individuals. Widen the filter to see charts.", icon=":material/visibility_off:")
    st.stop()

funnel = school_funnel(events)
tstats = transition_stats(events, s.as_of)
multi = int((people["n_programs"] >= 2).sum())
retained_alumni = int(funnel.iloc[-1]["People"])
flagged = len(refs)
enrolled = int((refs["status"] == "Enrolled").sum())

k = st.columns(5)
k[0].metric("Unique people reached", f"{len(people):,}", help=f"{len(records):,} program rows before de-duplication")
k[1].metric("Served by 2+ programs", f"{multi / max(len(people), 1):.0%}", help=f"{multi:,} people")
k[2].metric("School leavers in skilling within 6 months",
            f"{tstats['transition_rate']:.0%}" if tstats["transition_rate"] is not None else "n/a",
            help=f"Of {tstats['leavers_measurable']} leavers who left at least 6 months ago")
k[3].metric("School → skilling → job, still working at 6 months", f"{retained_alumni:,}",
            help="Former adopted-school students who, after leaving school, completed a Nirmaan course, "
                 "were placed, and were still working at the 6-month follow-up")
k[4].metric("Referrals converted to enrolment", f"{enrolled}/{flagged}" if flagged else "0",
            help="Flagged people who were contacted and enrolled in the next program")

left, right = st.columns(2)
with left:
    st.subheader("Reach without double counting")
    reach = program_reach(records, links)
    reach["Program"] = reach["program"].map(PROGRAM_LABELS)
    order = [PROGRAM_LABELS[p] for p in ["impact_hiring", "skilling", "school_adoption"] if p in set(reach["program"])]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=reach["Program"], x=reach["Rows"], name="Sheet rows", orientation="h",
                         marker_color=MUTED, text=reach["Rows"], textposition="outside", cliponaxis=False,
                         textfont=dict(color=INK_2), hovertemplate="%{y}: %{x} rows<extra></extra>"))
    fig.add_trace(go.Bar(y=reach["Program"], x=reach["People"], name="Unique people", orientation="h",
                         marker_color=ORDINAL_BLUE[5], text=reach["People"], textposition="outside",
                         cliponaxis=False, textfont=dict(color=INK_2),
                         hovertemplate="%{y}: %{x} people<extra></extra>"))
    style(fig, height=280, legend=True)
    fig.update_yaxes(categoryorder="array", categoryarray=order)
    fig.update_layout(barmode="group")
    chart(fig, reach[["Program", "Rows", "People"]], key="reach")
    st.caption("Rows double-count people who appear in several years or courses; people are counted once.")

with right:
    st.subheader("How connected are the programs?")
    counts = people["n_programs"].value_counts().reindex([1, 2, 3], fill_value=0)
    lab = {1: "1 program", 2: "2 programs", 3: "All 3 programs"}
    fig = go.Figure(go.Bar(
        x=[lab[i] for i in counts.index], y=counts.values, marker_color=[ORDINAL_BLUE[1], ORDINAL_BLUE[4], ORDINAL_BLUE[7]],
        text=[f"{v:,} ({v / max(len(people), 1):.0%})" for v in counts.values], textposition="outside",
        cliponaxis=False, textfont=dict(color=INK_2), hovertemplate="%{x}: %{y} people<extra></extra>"))
    style(fig, height=280)
    chart(fig, pd.DataFrame({"Programs": [lab[i] for i in counts.index], "People": counts.values}), key="connected")

st.subheader("School to livelihood")
st.caption("Everyone who studied in an adopted school, and how far they have come with Nirmaan since leaving.")
fig = go.Figure(go.Bar(
    y=funnel["Stage"], x=funnel["People"], orientation="h",
    marker_color=ORDINAL_BLUE[2:8][: len(funnel)],
    text=[f"{p:,} · {sh:.0%}" for p, sh in zip(funnel["People"], funnel["Share of school students"])],
    textposition="outside", cliponaxis=False, textfont=dict(color=INK_2),
    hovertemplate="%{y}: %{x} people<extra></extra>"))
style(fig, height=320)
fig.update_yaxes(autorange="reversed")
chart(fig, funnel.assign(**{"Share of school students": funnel["Share of school students"].map("{:.0%}".format)}),
      key="funnel")

left, right = st.columns(2)
with left:
    st.subheader("Time from leaving school to skilling")
    days = pd.Series(tstats["exit_to_skilling_days"])
    if days.empty:
        st.caption("No school leavers have joined skilling yet.")
    else:
        bins = pd.cut(days / 30.44, [-0.01, 3, 6, 9, 12, 1000], labels=["0-3", "3-6", "6-9", "9-12", "12+"])
        hist = bins.value_counts().sort_index()
        fig = go.Figure(go.Bar(x=hist.index.astype(str), y=hist.values, marker_color=ORDINAL_BLUE[5],
                               text=hist.values, textposition="outside", cliponaxis=False,
                               textfont=dict(color=INK_2), hovertemplate="%{x} months: %{y} people<extra></extra>"))
        style(fig, height=260)
        fig.update_xaxes(title="Months after leaving school")
        chart(fig, pd.DataFrame({"Months": hist.index.astype(str), "People": hist.values}), key="gap")
        notes = []
        if tstats["median_days_exit_to_skilling"] is not None:
            notes.append(f"Median {tstats['median_days_exit_to_skilling'] / 30.44:.1f} months.")
        if tstats["median_days_course_to_job"] is not None:
            notes.append(f"Median from course completion to first job: {tstats['median_days_course_to_job']:.0f} days.")
        if notes:
            st.caption(" ".join(notes))

with right:
    st.subheader("Referrals: did flags lead to action?")
    rules = q("SELECT rule_id, name FROM rule")
    rn = dict(zip(rules["rule_id"], rules["name"]))
    if refs.empty:
        st.caption("No referrals yet.")
    else:
        tab = refs.assign(Rule=refs["rule_id"].map(rn)).groupby(["Rule", "status"]).size().unstack(fill_value=0)
        statuses = ["New", "Contacted", "Enrolled", "Not reachable", "Not interested"]
        tab = tab.reindex(columns=statuses, fill_value=0)
        colors = {"New": MUTED, "Contacted": ORDINAL_BLUE[2], "Enrolled": ORDINAL_BLUE[6],
                  "Not reachable": "#f2a600", "Not interested": "#ee7fac"}
        fig = go.Figure()
        for stt in statuses:
            fig.add_trace(go.Bar(y=tab.index, x=tab[stt], name=stt, orientation="h", marker_color=colors[stt],
                                 marker_line=dict(color="#ffffff", width=2),
                                 hovertemplate="%{y}<br>" + stt + ": %{x}<extra></extra>"))
        style(fig, height=280, legend=True)
        fig.update_layout(barmode="stack")
        chart(fig, tab.reset_index(), key="refs")

st.subheader("Journeys behind the numbers")
st.caption("Anonymised: no names, schools, employers or exact dates; an age band and the year of each stage only. "
           "Shown only for people who consented to cross-program sharing.")
STAGE = {("school_adoption", "enrolled"): "Joined an adopted school",
         ("school_adoption", "completed"): "Passed school", ("school_adoption", "dropped"): "Left school early",
         ("skilling", "enrolled"): "Joined a skilling course", ("skilling", "completed"): "Completed the course",
         ("impact_hiring", "placed"): "Placed in a job", ("alumni", "milestone"): "Still working at 6 months"}
full = people[(people["n_programs"] == 3) & (people["consent_status"] == "yes")].sort_values("nirmaan_id")
for i, p in enumerate(full.head(3).itertuples(), 1):
    e = events[events["nirmaan_id"] == p.nirmaan_id].sort_values("event_id")
    steps, last = [], None
    for r in e.itertuples():
        label = STAGE.get((r.program, r.event_type))
        if label and label != last:
            steps.append(f"{label} ({pd.Timestamp(r.event_date).year})")
            last = label
    band = "age unknown"
    if pd.notna(p.birth_year):
        lo = (s.as_of.year - int(p.birth_year)) // 3 * 3
        band = f"aged {lo}-{lo + 2}"
    with st.container(border=True):
        st.markdown(f"**Beneficiary {i}**, {band}, {DIST.get(p.district_id, 'district not recorded')}")
        st.markdown(" → ".join(steps))
