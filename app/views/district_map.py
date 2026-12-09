"""District map: where Nirmaan works in Telangana, and how each district is doing."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import (ACCENT, PROGRAM_COLORS, PROGRAM_LABELS, can, district_names, goto, page_header, q,  # noqa: E402
                    require, require_registry, setup)
from maps import district_map  # noqa: E402
from pathways.reports import district_summary  # noqa: E402

setup("District Map", ":material/map:")
page_header("District Map", "Where Nirmaan works across Telangana, and how each district is doing.")
require("map")
require_registry()
DIST = district_names()

people = q("SELECT nirmaan_id, district_id, programs, n_programs FROM person")
events = q("SELECT nirmaan_id, program, event_type FROM journey_event")
refs = q("SELECT nirmaan_id, status, active FROM referral")
summ = district_summary(people, events, refs, list(DIST))
summ["district"] = summ["district_id"].map(DIST)

METRICS = {
    "Beneficiaries reached": dict(value="people", fmt="{:,.0f}"),
    "Eligible for the next stage": dict(value="eligible", fmt="{:,.0f}"),
    "Placed in a job": dict(value="placed", fmt="{:,.0f}"),
    "Served by 2+ programmes": dict(value="multi_share", fmt="{:.0%}", rate_of=("multi_program", "people")),
}
metric = st.segmented_control("Shade districts by", list(METRICS), default="Beneficiaries reached",
                                key="map_metric") or "Beneficiaries reached"
m = METRICS[metric]

covered = summ[summ["people"] > 0]
SUPPRESS = None if can("profile") else 10   # aggregate-only roles: hide counts that small


def num(v) -> str:
    v = int(v)
    return f"<{SUPPRESS}" if SUPPRESS and 0 <= v < SUPPRESS else f"{v:,}"

ui.metric_cards([
    {"label": "Districts covered", "value": f"{len(covered)}", "note": "Nirmaan's districts in Telangana",
     "accent": ACCENT["navy"]},
    {"label": "Most beneficiaries", "value": covered.sort_values("people").iloc[-1]["district"] if len(covered) else "-",
     "note": f"{int(covered['people'].max()):,} beneficiaries" if len(covered) else "", "accent": ACCENT["slate"]},
    {"label": "Highest multi-programme share",
     "value": covered.sort_values("multi_share").iloc[-1]["district"] if len(covered) else "-",
     "note": f"{covered['multi_share'].max():.0%} in 2+ programmes" if len(covered) else "", "accent": ACCENT["teal"]},
    {"label": "Waiting for a next step", "value": f"{int(summ['eligible'].sum()):,}",
     "note": "Flagged for outreach", "tone": "warn", "accent": ACCENT["action"]},
])

options = list(covered.sort_values("people", ascending=False)["district_id"])
selected = st.session_state.get("map_district")
if selected not in options:
    selected = options[0] if options else None
left, right = st.columns([3, 2], gap="medium")
with ui.panel(left, "bigmap"):
    ui.h3(f"Telangana · {metric}", "Click a district marker for its details. Shading uses the 2016 district "
                                   "boundaries; each Nirmaan district has its own marker.")
    fig = district_map(summ, m["value"], metric, rate_of=m.get("rate_of"), fmt=m["fmt"], height=480,
                       selected=DIST.get(selected) if selected else None, horizontal_scale=True,
                       suppress_below=SUPPRESS,
                       hover_cols={"people": "Beneficiaries", "multi_share": "In 2+ programmes",
                                   "placed": "Placed", "eligible": "Eligible for next stage"})
    ev = st.plotly_chart(fig, width="stretch", config={"displayModeBar": False, "scrollZoom": False},
                         on_select="rerun", selection_mode="points", key="big_map")
    pts = (ev.selection or {}).get("points", []) if ev else []
    picked = [p.get("customdata") for p in pts if p.get("customdata")]
    if picked:
        did = picked[0][0] if isinstance(picked[0], list) else picked[0]
        if did in DIST and did != selected:
            st.session_state["map_district"] = did
            st.rerun()

with ui.panel(right, "district_detail"):
    if not options:
        st.caption("No beneficiaries yet.")
        st.stop()
    selected = st.selectbox("District", options, index=options.index(selected), format_func=DIST.get,
                            key="map_pick", on_change=lambda: st.session_state.update(
                                map_district=st.session_state["map_pick"]))
    r = summ.set_index("district_id").loc[selected]
    ui.html_block(ui.tiles([
        ("Beneficiaries", num(r["people"])), ("In 2+ programmes", f"{r['multi_share']:.0%}"),
        ("Placed in a job", num(r["placed"])), ("Working at 6 months", num(r["retained"])),
    ], cols=2))
    ui.h3("Programme mix", "People in each programme area (people can be in several)")
    top = max(int(r["school_adoption"]), int(r["skilling"]), int(r["impact_hiring"]), 1)
    ui.html_block(ui.bars([(PROGRAM_LABELS[p], int(r[p]), num(r[p]), PROGRAM_COLORS[p])
                           for p in ["school_adoption", "skilling", "impact_hiring"]], top))
    ui.h3("Next steps waiting", f"{num(r['eligible'])} people flagged and not yet contacted · "
                                f"{num(r['enrolled_from_referral'])} already enrolled from a referral")
    if can("profile"):
        if st.button(f"See beneficiaries in {DIST[selected]} →", width="stretch"):
            goto("beneficiaries", ben_d=DIST[selected])

with ui.panel(st, "district_table"):
    ui.h3("All districts", "Sorted by beneficiaries reached")
    table = summ.sort_values("people", ascending=False)
    cols = {"people": "People", "school_adoption": "School", "skilling": "Skilling", "impact_hiring": "Hiring",
            "placed": "Placed", "retained": "At 6 months", "eligible": "Eligible"}
    out = pd.DataFrame({"District": table["district"], "In 2+ programmes": table["multi_share"] * 100,
                        **{lab: table[c].map(num) if SUPPRESS else table[c] for c, lab in cols.items()}})
    out = out[["District"] + list(cols.values())[:1] + ["In 2+ programmes"] + list(cols.values())[1:]]
    st.dataframe(out, hide_index=True, width="stretch", column_config={
        "District": st.column_config.TextColumn(width="medium"),
        **({lab: st.column_config.TextColumn(lab, alignment="right") for lab in cols.values()} if SUPPRESS else {}),
        "In 2+ programmes": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%",
                                                            width="medium")})
    st.caption("Map boundaries: Telangana's 10 districts as drawn in 2016 (MIT-licensed data from the Tank "
               "Information System, Govt. of Telangana). Medchal-Malkajgiri lies inside the old Rangareddy and "
               "Sangareddy inside the old Medak outline.")
