"""Reports & analytics for leadership, funders and M&E. Aggregates only, no personal data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import io  # noqa: E402

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from charts import sankey  # noqa: E402
from common import (ACCENT, INK_2, MUTED, ORDINAL_TEAL, PROGRAM_COLORS, PROGRAM_LABELS,  # noqa: E402
                    chart, district_names, page_header, q, require, require_registry, setup, style)
from pathways.config import settings  # noqa: E402
from pathways.metrics import program_reach, school_funnel, transition_stats  # noqa: E402
from pathways.reports import cohorts, district_summary, program_performance, transitions  # noqa: E402

setup("Reports & Analytics", ":material/monitoring:")
page_header("Reports & Analytics", "Programme performance, completion rates and how beneficiaries move between "
            "programmes. Aggregates only: no names or contact details.")
require("reports")
run = require_registry()
s = settings()
DIST = district_names()

people = q("SELECT * FROM person")
events = q("SELECT * FROM journey_event")
records = q("SELECT source_record_id, program FROM source_record WHERE program <> 'registration'")
links = q("SELECT source_record_id, nirmaan_id FROM link")
refs = q("SELECT * FROM referral")

# ---- one filter row scoping every chart
f1, f2, f3 = st.columns([3, 3, 1.4])
districts = f1.multiselect("District", sorted(DIST, key=DIST.get), format_func=DIST.get,
                           placeholder="All districts")
areas = f2.multiselect("Programme area", ["school_adoption", "skilling", "impact_hiring"],
                       format_func=PROGRAM_LABELS.get, placeholder="All programme areas",
                       help="Keeps people who took part in any of the chosen areas.")
if districts:
    people = people[people["district_id"].isin(districts)]
if areas:
    people = people[people["programs"].fillna("").map(lambda x: any(a in x.split(",") for a in areas))]
ids = set(people["nirmaan_id"])
events = events[events["nirmaan_id"].isin(ids)]
links = links[links["nirmaan_id"].isin(ids)]
records = records[records["source_record_id"].isin(set(links["source_record_id"]))]
refs = refs[refs["nirmaan_id"].isin(ids)]

# Small-group protection: a filtered view of a handful of people can identify them.
MIN_GROUP = 10
if (districts or areas) and len(people) < MIN_GROUP:
    ui.metric_cards([{"label": "Unique people reached", "value": "<10" if len(people) else "0"}], cols=4)
    st.info(f"Fewer than {MIN_GROUP} people match this filter, so the breakdown is hidden to avoid identifying "
            "individuals. Widen the filter to see charts.", icon=":material/visibility_off:")
    st.stop()

funnel = school_funnel(events)
tstats = transition_stats(events, s.as_of)
perf = program_performance(events)
multi = int((people["n_programs"] >= 2).sum())
exited = perf["Completed"].sum() + perf["Dropped out"].sum()

# ---- export (aggregates only)
perf_out = perf.drop(columns=["program"]).rename(columns={"Program": "Programme"}).assign(**{
    "Completion rate": perf["Completion rate"].map(lambda v: None if pd.isna(v) else round(100 * v, 1))})
dist_out = district_summary(people, events, refs, list(DIST)).assign(District=lambda d: d["district_id"].map(DIST))
with f3:
    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        perf_out.to_excel(xw, sheet_name="Programme performance", index=False)
        dist_out.drop(columns=["district_id"]).to_excel(xw, sheet_name="Districts", index=False)
        funnel.to_excel(xw, sheet_name="School to livelihood", index=False)
        transitions(events).to_excel(xw, sheet_name="Transitions", index=False)
    st.download_button("Export report", buf.getvalue(), "nirmaan-impact-report.xlsx", icon=":material/download:",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary", width="stretch", help="Excel workbook: aggregates only")

# headline for funders: of school leavers who left at least a year ago, how many are now in a job?
_ev = events.assign(event_date=pd.to_datetime(events["event_date"]))
_exit = _ev[(_ev["program"] == "school_adoption") & _ev["event_type"].isin(["completed", "dropped"])] \
    .groupby("nirmaan_id")["event_date"].max()
_exit = _exit[_exit <= pd.Timestamp(s.as_of) - pd.Timedelta(days=365)]
_placed = _ev[(_ev["event_type"] == "placed") & _ev["nirmaan_id"].isin(_exit.index)]
_placed = _placed[_placed["event_date"] >= _placed["nirmaan_id"].map(_exit)]
leavers_n = len(_exit)
leavers_job = _placed["nirmaan_id"].nunique()
ui.metric_cards([
    {"label": "Beneficiaries served", "value": f"{len(people):,}", "accent": ACCENT["navy"],
     "note": f"{len(records):,} programme rows before de-duplication"},
    {"label": "Programme completion", "value": f"{perf['Completed'].sum() / exited:.0%}" if exited else "n/a",
     "note": "Of people who finished or left", "accent": ACCENT["slate"]},
    {"label": "Served by 2+ programmes", "value": f"{multi / max(len(people), 1):.0%}", "note": f"{multi:,} people",
     "accent": ACCENT["teal"]},
    {"label": "School leavers in skilling ≤ 6 months",
     "value": f"{tstats['transition_rate']:.0%}" if tstats["transition_rate"] is not None else "n/a",
     "note": f"Of {tstats['leavers_measurable']} who left 6+ months ago", "accent": ACCENT["mint"]},
    {"label": "School leavers now in a job", "value": f"{leavers_job / leavers_n:.0%}" if leavers_n else "n/a",
     "note": f"{leavers_job:,} of {leavers_n:,} who left school 12+ months ago", "accent": ACCENT["action"]},
])

overview, programmes_tab, districts_tab, stories_tab = st.tabs(
    ["Overview", "Programmes", "Districts", "Journeys behind the numbers"])

# ---------------------------------------------------------------- overview
with overview:
    with ui.panel(st, "funnel"):
        ui.h3("School to livelihood", "Everyone who studied in an adopted school, and how far they have come with "
              "Nirmaan since leaving")
        fig = go.Figure(go.Bar(
            y=funnel["Stage"], x=funnel["People"], orientation="h",
            marker_color=ORDINAL_TEAL[2:8][: len(funnel)],
            text=[f"{p:,} · {sh:.0%}" for p, sh in zip(funnel["People"], funnel["Share of school students"])],
            textposition="outside", cliponaxis=False, textfont=dict(color=INK_2),
            hovertemplate="%{y}: %{x} people<extra></extra>"))
        style(fig, height=300)
        fig.update_yaxes(autorange="reversed")
        chart(fig, funnel.assign(**{"Share of school students": funnel["Share of school students"].map(
            "{:.0%}".format)}), key="funnel")
    with ui.panel(st, "sankey"):
        ui.h3("How beneficiaries move between programmes", "Band width = people; grey = no next step yet")
        flows = transitions(events)
        if flows.empty:
            st.caption("No transitions in this selection.")
        else:
            chart(sankey(flows, height=420), flows.rename(columns={"source": "From", "target": "To",
                                                                   "people": "People"}), key="sankey")

# ---------------------------------------------------------------- programmes
with programmes_tab:
    with ui.panel(st, "performance"):
        ui.h3("Programme performance", "Unique people per programme area")
        st.dataframe(perf.drop(columns=["program"]).rename(columns={"Program": "Programme"}), hide_index=True,
                     width="stretch", column_config={
                         "Programme": st.column_config.TextColumn(width="medium"),
                         "Completion rate": st.column_config.ProgressColumn("Completion rate", min_value=0,
                                                                            max_value=1, format="percent"),
                         "Median days to complete": st.column_config.NumberColumn(format="%d days")})
        st.caption("Impact Hiring: People = placed, Completed = still working at the 6-month follow-up, "
                   "Dropped out = left the job. Completion rate counts only people who finished or left.")
    c1, c2 = st.columns(2, gap="medium")
    with ui.panel(c1, "cohorts"):
        ui.h3("New beneficiaries per year, by first programme",
              f"{s.as_of.year} is a partial year (data as of {s.as_of:%d %b %Y})")
        cohort = cohorts(events)
        if len(cohort):
            fig = go.Figure()
            for prog in ["school_adoption", "skilling", "impact_hiring"]:
                c = cohort[cohort["Program"] == PROGRAM_LABELS[prog]]
                fig.add_trace(go.Bar(x=c["Year"], y=c["People"], name=PROGRAM_LABELS[prog],
                                     marker_color=PROGRAM_COLORS[prog], marker_line=dict(color="#ffffff", width=2),
                                     hovertemplate="%{x} · " + PROGRAM_LABELS[prog] + ": %{y} people<extra></extra>"))
            style(fig, height=280, legend=True)
            fig.update_layout(barmode="stack")
            fig.update_xaxes(dtick=1)
            chart(fig, cohort.rename(columns={"Program": "First programme"}), key="cohorts")
    with ui.panel(c2, "gap"):
        ui.h3("Time from leaving school to skilling", "Months between leaving school and joining a course")
        days = pd.Series(tstats["exit_to_skilling_days"])
        if days.empty:
            st.caption("No school leavers have joined skilling yet.")
        else:
            bins = pd.cut(days / 30.44, [-0.01, 3, 6, 9, 12, 1000], labels=["0-3", "3-6", "6-9", "9-12", "12+"])
            hist = bins.value_counts().sort_index()
            fig = go.Figure(go.Bar(x=hist.index.astype(str), y=hist.values, marker_color=ORDINAL_TEAL[5],
                                   text=hist.values, textposition="outside", cliponaxis=False,
                                   textfont=dict(color=INK_2),
                                   hovertemplate="%{x} months: %{y} people<extra></extra>"))
            style(fig, height=280)
            fig.update_xaxes(title="Months after leaving school")
            chart(fig, pd.DataFrame({"Months": hist.index.astype(str), "People": hist.values}), key="gap")
            notes = []
            if tstats["median_days_exit_to_skilling"] is not None:
                notes.append(f"Median {tstats['median_days_exit_to_skilling'] / 30.44:.1f} months.")
            if tstats["median_days_course_to_job"] is not None:
                notes.append(f"Median from course completion to first job: "
                             f"{tstats['median_days_course_to_job']:.0f} days.")
            if notes:
                st.caption(" ".join(notes))
    with ui.panel(st, "reach"):
        ui.h3("Reach without double counting", "Sheet rows count a person once per year or course; people are "
              "counted once")
        reach = program_reach(records, links)
        reach["Programme"] = reach["program"].map(PROGRAM_LABELS)
        order = [PROGRAM_LABELS[p] for p in ["impact_hiring", "skilling", "school_adoption"]
                 if p in set(reach["program"])]
        fig = go.Figure()
        fig.add_trace(go.Bar(y=reach["Programme"], x=reach["Rows"], name="Sheet rows", orientation="h",
                             marker_color=MUTED, text=reach["Rows"], textposition="outside", cliponaxis=False,
                             textfont=dict(color=INK_2), hovertemplate="%{y}: %{x} rows<extra></extra>"))
        fig.add_trace(go.Bar(y=reach["Programme"], x=reach["People"], name="Unique people", orientation="h",
                             marker_color=ORDINAL_TEAL[6], text=reach["People"], textposition="outside",
                             cliponaxis=False, textfont=dict(color=INK_2),
                             hovertemplate="%{y}: %{x} people<extra></extra>"))
        style(fig, height=250, legend=True)
        fig.update_yaxes(categoryorder="array", categoryarray=order)
        fig.update_layout(barmode="group", legend=dict(traceorder="reversed"))
        chart(fig, reach[["Programme", "Rows", "People"]], key="reach")

# ---------------------------------------------------------------- districts
with districts_tab:
    with ui.panel(st, "districts"):
        ui.h3("Placements by district", "Bar = people reached; inner bar = placed in a job")
        dd = dist_out[dist_out["people"] > 0].sort_values("people", ascending=True)
        share = (dd["placed"] / dd["people"]).fillna(0)
        fig = go.Figure()
        fig.add_trace(go.Bar(y=dd["District"], x=dd["people"], name="People reached", orientation="h",
                             marker_color=ORDINAL_TEAL[1], width=0.72,
                             text=[f"{p:,} · {s_:.0%} placed" for p, s_ in zip(dd["people"], share)],
                             textposition="outside", cliponaxis=False, textfont=dict(color=INK_2, size=12),
                             hovertemplate="%{y}: %{x} people<extra></extra>"))
        fig.add_trace(go.Bar(y=dd["District"], x=dd["placed"], name="Placed in a job", orientation="h",
                             marker_color=ORDINAL_TEAL[7], width=0.34,
                             hovertemplate="%{y}: %{x} placed<extra></extra>"))
        style(fig, height=60 + 38 * len(dd), legend=True)
        fig.update_layout(barmode="overlay", uniformtext=dict(minsize=11, mode="show"))
        chart(fig, dd[["District", "people", "multi_program", "placed", "retained", "eligible"]].rename(columns={
            "people": "People", "multi_program": "In 2+ programmes", "placed": "Placed",
            "retained": "Working at 6 months", "eligible": "Eligible for next stage"}), key="districts")

# ---------------------------------------------------------------- stories
with stories_tab:
    with ui.panel(st, "stories"):
        ui.h3("Journeys behind the numbers", "Anonymised: no names, schools, employers or exact dates; an age band "
              "and the year of each stage only. Shown only for people who consented to cross-programme sharing.")
        STAGE = {("school_adoption", "enrolled"): "Joined an adopted school",
                 ("school_adoption", "completed"): "Passed school", ("school_adoption", "dropped"): "Left school early",
                 ("skilling", "enrolled"): "Joined a skilling course", ("skilling", "completed"): "Completed the course",
                 ("impact_hiring", "placed"): "Placed in a job", ("alumni", "milestone"): "Still working at 6 months"}
        full = people[(people["n_programs"] == 3) & (people["consent_status"] == "yes")].sort_values("nirmaan_id")
        if full.empty:
            st.caption("No consented journeys across all three programmes in this selection.")
        for i, p in enumerate(full.head(4).itertuples(), 1):
            e = events[events["nirmaan_id"] == p.nirmaan_id].sort_values("event_id")
            steps, last = [], None
            for r in e.itertuples():
                label = STAGE.get((r.program, r.event_type))
                if label and label != last:
                    steps.append((label, pd.Timestamp(r.event_date).year, PROGRAM_COLORS.get(r.program, "#5B91A3")))
                    last = label
            band = "age unknown"
            if pd.notna(p.birth_year):
                lo = (s.as_of.year - int(p.birth_year)) // 3 * 3
                band = f"aged {lo}-{lo + 2}"
            with st.container(border=True):
                st.markdown(f"**Beneficiary {i}** · {band} · {DIST.get(p.district_id, 'district not recorded')}")
                ui.html_block(ui.timeline([{"title": lab, "date": str(y), "color": c} for lab, y, c in steps]))
