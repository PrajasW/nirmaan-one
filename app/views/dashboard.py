"""Dashboard: one overview of beneficiaries and programmes, built from the linked registry."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from charts import sankey  # noqa: E402
from common import (ACCENT, PROGRAM_COLORS, PROGRAM_LABELS, active_ids, can, chart, district_names,  # noqa: E402
                    nav_link, page_header, q, require, require_registry, setup, style, txt)
from maps import district_map  # noqa: E402
from pathways.config import settings  # noqa: E402
from pathways.programmes import sheet_programmes  # noqa: E402
from pathways.reports import district_summary, transitions  # noqa: E402

setup("Dashboard", ":material/space_dashboard:")
page_header("Dashboard", "An overview of beneficiary impact and programme performance.")
require("dashboard")
run = require_registry()
as_of = settings().as_of
names_ok = can("profile")   # leadership and funders see aggregates only

people = q("SELECT * FROM person")
events = q("SELECT nirmaan_id, program, event_type, event_date, title, details FROM journey_event")
refs = q("SELECT r.*, ru.name AS rule_name, ru.target_program FROM referral r LEFT JOIN rule ru USING (rule_id) "
         "WHERE r.active")
progs = q("SELECT * FROM programme")
DIST = district_names()

events["event_date"] = pd.to_datetime(events["event_date"])
active = active_ids(events, as_of)
eligible = int((refs["status"] == "New").sum())
year_ev = events[events["event_date"] > pd.Timestamp(as_of) - pd.Timedelta(days=365)]
n_units = len(sheet_programmes(year_ev)) + (int((progs["status"] == "Active").sum()) if len(progs) else 0)
multi = int((people["n_programs"] >= 2).sum())

ui.hero(f"{run['rows']:,} rows from 3 programme sheets → {len(people):,} people",
        f"{multi:,} journeys across programmes · {len(active):,} active in the last 12 months · "
        f"{eligible:,} ready for a next step. One record per person, though the source sheets share no ID.")

ui.metric_cards([
    {"label": "Total beneficiaries", "value": f"{len(people):,}",
     "note": f"From {run['rows']:,} sheet rows · {run['rows'] - len(people):,} merged", "accent": ACCENT["navy"]},
    {"label": "Active beneficiaries", "value": f"{len(active):,}", "accent": ACCENT["slate"],
     "note": f"{len(active) / max(len(people), 1):.0%} with activity in the last 12 months", "tone": "up"},
    {"label": "Active schools, batches & employers", "value": f"{n_units:,}", "accent": ACCENT["teal"],
     "note": "Across 3 programme areas · last 12 months"},
    {"label": "Eligible for next stage", "value": f"{eligible:,}", "accent": ACCENT["action"],
     "note": "Flagged for outreach", "tone": "warn"},
])

# ---------------------------------------------------------------- pathway
c1, c2 = st.columns([2, 1], gap="medium")
counts = {p: int(people["programs"].fillna("").str.contains(p).sum())
          for p in ["school_adoption", "skilling", "impact_hiring"]}
counts["alumni"] = int(events.loc[events["program"] == "alumni", "nirmaan_id"].nunique())
with ui.panel(c1, "pathway"):
    ui.h3("How beneficiaries move through Nirmaan", "From an adopted school to skilling, a job, and still working "
          "at 6 months · band width = people")
    flows = transitions(events)
    if flows.empty:
        st.caption("No movement between programmes yet.")
    else:
        chart(sankey(flows, height=330), flows.rename(columns={"source": "From", "target": "To", "people": "People"}),
              key="dash_sankey")
with ui.panel(c2, "journey"):
    ui.h3("Beneficiaries by stage", "Unique people who reached each stage")
    top = max(counts.values()) or 1
    ui.html_block(ui.bars([(PROGRAM_LABELS[p], n, f"{n:,}", PROGRAM_COLORS[p]) for p, n in counts.items()], top))
    st.caption(f"{multi:,} people ({multi / max(len(people), 1):.0%}) were served by more than one programme. "
               "Alumni are people still working 6 months after placement.")

# ---------------------------------------------------------------- map + transitions
c1, c2 = st.columns([2, 1], gap="medium")
summ = district_summary(people, events[["nirmaan_id", "program", "event_type"]], refs, list(DIST))
with ui.panel(c1, "map"):
    ui.h3("Where Nirmaan works", "Telangana districts shaded by unique beneficiaries")
    fig = district_map(summ, "people", "Beneficiaries", height=390, labels=False, horizontal_scale=True,
                       suppress_below=None if names_ok else 10,
                       hover_cols={"multi_share": "In 2+ programmes", "eligible": "Eligible for next stage"})
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="dash_map")
    nav_link("map", "Open the district map")
with ui.panel(c2, "transitions"):
    ui.h3("Upcoming transitions", "Flagged for the next stage, by rule")
    by_rule = refs.groupby("rule_name").agg(n=("referral_id", "size"),
                                            new=("status", lambda s: int((s == "New").sum())))
    by_rule = by_rule.sort_values("n", ascending=False)
    ui.html_block(ui.bars([(name, int(r.n), f"{int(r.n)} · {int(r.new)} not contacted", ACCENT["teal"])
                           for name, r in by_rule.iterrows()]))
    ui.small("A flag is an offer to reach out, never an automatic decision.")
    nav_link("eligibility", "View all transitions")

# ---------------------------------------------------------------- recent activity
c1, c2 = st.columns(2, gap="medium")
ev_past = events[events["event_date"] <= pd.Timestamp(as_of)]
if names_ok:
    with ui.panel(c1, "recent"):
        ui.h3("Recent beneficiaries", "Latest people to join a Nirmaan programme")
        first = ev_past.sort_values("event_date").drop_duplicates("nirmaan_id", keep="first")
        last_ev = ev_past.sort_values("event_date").drop_duplicates("nirmaan_id", keep="last").set_index("nirmaan_id")
        recent = first.sort_values("event_date", ascending=False).head(6)
        rows = []
        for r in recent.itertuples():
            p = people[people["nirmaan_id"] == r.nirmaan_id]
            if p.empty:
                continue
            p = p.iloc[0]
            lv = last_ev.loc[r.nirmaan_id] if r.nirmaan_id in last_ev.index else None
            status = ("Completed" if lv is not None and lv["event_type"] in ("completed", "placed") else
                      "Dropped" if lv is not None and lv["event_type"] == "dropped" else "In progress")
            rows.append(f"<tr><td><b>{ui.esc(txt(p['display_name'], '(no name)'))}</b></td>"
                        f"<td>{ui.esc(PROGRAM_LABELS.get(r.program, r.program))}</td>"
                        f"<td>{ui.esc(DIST.get(p['district_id'], '-'))}</td><td>{ui.pill(status)}</td></tr>")
        cell = "<td style='padding:9px 8px;border-top:1px solid #edf1f4'>"
        ui.html_block("<table style='width:100%;border-collapse:collapse;font-size:13px'>"
                      "<thead><tr style='text-align:left;color:#52675a;font-size:12px;background:#f2f6f8'>"
                      "<th style='padding:9px 8px'>Name</th><th>Programme</th><th>District</th><th>Status</th></tr>"
                      "</thead><tbody>" + "".join(rows).replace("<td>", cell) + "</tbody></table>")
        nav_link("beneficiaries", "View all beneficiaries")
    with ui.panel(c2, "activity"):
        ui.h3("Latest activity", "What happened most recently across programmes")
        latest = (ev_past.sort_values("event_date", ascending=False)
                  .assign(day=lambda d: d["event_date"].dt.date).drop_duplicates(["nirmaan_id", "day"]).head(6))
        who = dict(zip(people["nirmaan_id"], people["display_name"]))
        ui.html_block(ui.timeline([
            {"title": f"{txt(who.get(r.nirmaan_id), '(no name)')} · {PROGRAM_LABELS.get(r.program, r.program)}",
             "date": r.event_date.strftime("%d %b %Y"), "text": r.title,
             "color": PROGRAM_COLORS.get(r.program, "#5B91A3")} for r in latest.itertuples()]))
else:
    # aggregates only: new enrolments per month, and this year's outcomes
    with ui.panel(c1, "monthly"):
        ui.h3("New enrolments per month", "Last 12 months, by programme")
        last12 = ev_past[(ev_past["event_type"].isin(["enrolled", "placed"]))
                         & (ev_past["event_date"] > pd.Timestamp(as_of) - pd.Timedelta(days=365))]
        m = last12.assign(month=last12["event_date"].dt.to_period("M").dt.to_timestamp()) \
            .groupby(["month", "program"]).size().unstack(fill_value=0)
        fig = go.Figure()
        for prog in ["school_adoption", "skilling", "impact_hiring"]:
            if prog in m:
                fig.add_trace(go.Bar(x=m.index, y=m[prog], name=PROGRAM_LABELS[prog],
                                     marker_color=PROGRAM_COLORS[prog], marker_line=dict(color="#ffffff", width=1.5),
                                     hovertemplate="%{x|%b %Y}: %{y}<extra>" + PROGRAM_LABELS[prog] + "</extra>"))
        style(fig, height=280, legend=True)
        fig.update_layout(barmode="stack")
        fig.update_xaxes(tickformat="%b %y", dtick="M2")
        table = m.rename(columns=PROGRAM_LABELS).reset_index()
        table["month"] = pd.to_datetime(table["month"]).dt.strftime("%b %Y")
        chart(fig, table, key="dash_monthly")
    with ui.panel(c2, "outcomes"):
        ui.h3("Outcomes in the last 12 months")
        year = ev_past[ev_past["event_date"] > pd.Timestamp(as_of) - pd.Timedelta(days=365)]

        def n(prog, et):
            return int(year.loc[(year["program"] == prog) & (year["event_type"] == et), "nirmaan_id"].nunique())

        ui.html_block(ui.tiles([
            ("Passed school", f"{n('school_adoption', 'completed'):,}"),
            ("Completed a course", f"{n('skilling', 'completed'):,}"),
            ("Placed in a job", f"{n('impact_hiring', 'placed'):,}"),
            ("Still working at 6 months", f"{n('alumni', 'milestone'):,}"),
        ], cols=2))
        st.caption("Aggregates only. Individual journeys are visible to programme staff and the M&E team.")
