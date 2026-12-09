"""Charts shared by several pages: the programme-to-programme Sankey and referral outcomes."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from common import FONT, INK, PROGRAM_COLORS, style

STAGES = ["School Adoption", "Skill Development", "Impact Hiring", "Still working at 6 months"]
ENDS = {"Still in school": ("School Adoption", 0.36), "Not yet in skilling": ("School Adoption", 0.36),
        "Still in a course": ("Skill Development", 0.68), "Not yet placed": ("Skill Development", 0.68),
        "Not yet at 6 months": ("Impact Hiring", 0.99)}
STAGE_COLOR = {"School Adoption": PROGRAM_COLORS["school_adoption"], "Skill Development": PROGRAM_COLORS["skilling"],
               "Impact Hiring": PROGRAM_COLORS["impact_hiring"],
               "Still working at 6 months": PROGRAM_COLORS["alumni"]}
STAGE_X = {"School Adoption": 0.01, "Skill Development": 0.36, "Impact Hiring": 0.68,
           "Still working at 6 months": 0.99}
STAGE_Y = {"School Adoption": 0.40, "Skill Development": 0.30, "Impact Hiring": 0.22,
           "Still working at 6 months": 0.10, "Still in school": 0.86, "Not yet in skilling": 0.70,
           "Still in a course": 0.86, "Not yet placed": 0.66, "Not yet at 6 months": 0.48}
STATUS_COLORS = {"New": "#c2c2c2", "Contacted": "#7fb0c1", "Enrolled": "#2F4A63", "Not reachable": "#a45c12",
                 "Not interested": "#8a96a0"}


def _rgba(hex_: str, a: float) -> str:
    h = hex_.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def sankey(flows: pd.DataFrame, height: int = 420) -> go.Figure:
    """School → Skilling → Hiring → still working. Each stage also ends in its own quiet grey node, so a stage's
    height equals everyone who reached it. People who joined at a later stage enter that stage's node directly."""
    f = flows[~flows["source"].str.startswith("Joined at")].copy()
    order = STAGES + list(ENDS)
    nodes = [n for n in order if n in set(f["source"]) | set(f["target"])]
    joined = flows[flows["source"].str.startswith("Joined at")].groupby("target")["people"].sum()
    totals = {n: int(max(f.loc[f["source"] == n, "people"].sum(),
                         f.loc[f["target"] == n, "people"].sum() + joined.get(n, 0))) for n in nodes}
    color = {n: STAGE_COLOR.get(n, "#d5dee3") for n in nodes}
    fig = go.Figure(go.Sankey(
        arrangement="fixed",
        node=dict(label=[f"{n}  {totals[n]:,}" for n in nodes], color=[color[n] for n in nodes],
                  x=[STAGE_X.get(n, ENDS.get(n, (None, 0.99))[1]) for n in nodes], y=[STAGE_Y[n] for n in nodes],
                  pad=18, thickness=16, line=dict(color="#ffffff", width=1),
                  hovertemplate="%{label}<extra></extra>"),
        link=dict(source=[nodes.index(a) for a in f["source"]], target=[nodes.index(b) for b in f["target"]],
                  value=f["people"],
                  color=[_rgba(STAGE_COLOR[a], 0.14 if b in ENDS else 0.4) for a, b in zip(f["source"], f["target"])],
                  hovertemplate="%{source.label} → %{target.label}<br>%{value:,} people<extra></extra>")))
    fig.update_layout(height=height, margin=dict(l=6, r=6, t=10, b=24), paper_bgcolor="#ffffff",
                      font=dict(family=FONT, size=12, color=INK))
    return fig


def referral_outcomes(refs: pd.DataFrame, rule_names: dict) -> tuple[go.Figure, pd.DataFrame]:
    statuses = list(STATUS_COLORS)
    tab = (refs.assign(Rule=refs["rule_id"].map(rule_names).fillna(refs["rule_id"]))
           .groupby(["Rule", "status"]).size().unstack(fill_value=0).reindex(columns=statuses, fill_value=0))
    fig = go.Figure()
    for stt in statuses:
        fig.add_trace(go.Bar(y=tab.index, x=tab[stt], name=stt, orientation="h", marker_color=STATUS_COLORS[stt],
                             marker_line=dict(color="#ffffff", width=2),
                             hovertemplate="%{y}<br>" + stt + ": %{x}<extra></extra>"))
    style(fig, height=60 + 42 * max(len(tab), 1), legend=True)
    fig.update_layout(barmode="stack")
    out = tab.reset_index()
    out["Flagged"] = tab.sum(axis=1).values
    out["Enrolled %"] = [f"{e / f:.0%}" if f else "-" for e, f in zip(out["Enrolled"], out["Flagged"])]
    return fig, out
