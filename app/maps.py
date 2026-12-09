"""District map of Telangana: Nirmaan's districts shaded by a metric, with a glowing marker per district.

Boundaries: the 10 Telangana districts as drawn in 2016 (data/masters/telangana_districts.geojson,
MIT licence, see telangana_districts.LICENSE). Nirmaan's district list uses the newer districts, so
Medchal-Malkajgiri sits inside the old Rangareddy outline and Sangareddy inside old Medak: the
shading adds those up, and each Nirmaan district keeps its own marker with its exact numbers.
No map tiles are used, so the map works offline.
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from common import FONT, INK, INK_2
from pathways.config import settings

TEAL_RAMP = [[0.0, "#a3cbd6"], [0.25, "#7fb0c1"], [0.5, "#5B91A3"], [0.75, "#3f6d86"], [1.0, "#2F4A63"]]
EMPTY_FILL = "#e9eef1"
# the four districts around Hyderabad sit close together: spread their labels out
LABEL_POS = {"HYD": "bottom right", "MDL": "top right", "RRD": "middle left", "SRD": "top left",
             "MBN": "bottom center", "NLG": "bottom center", "KMM": "bottom center"}


@lru_cache(maxsize=1)
def geojson() -> dict:
    return json.loads((settings().masters_dir / "telangana_districts.geojson").read_text())


def districts() -> pd.DataFrame:
    return pd.read_csv(settings().masters_dir / "districts.csv")


def region_names() -> list[str]:
    return [f["properties"]["name"] for f in geojson()["features"]]


def district_map(summary: pd.DataFrame, value: str, label: str, *, rate_of: tuple[str, str] | None = None,
                 fmt: str = "{:,.0f}", height: int = 520, selected: str | None = None,
                 hover_cols: dict[str, str] | None = None, markers: bool = True, labels: bool = True,
                 horizontal_scale: bool = False, suppress_below: int | None = None) -> go.Figure:
    """summary: one row per district_id with the metric columns.

    value: column to shade by. rate_of=(numerator, denominator) for a rate, so old-district
    regions that hold two Nirmaan districts are combined properly.
    hover_cols: extra columns for the marker tooltip {column: label}.
    suppress_below: show counts under this as "<n" (aggregate-only roles).
    """
    def show(v, f=fmt):
        if suppress_below and isinstance(v, (int, float)) and not pd.isna(v) and float(v).is_integer() \
                and 0 <= v < suppress_below:
            return f"<{suppress_below}"
        return f.format(v)

    summary = summary.drop(columns=[c for c in ("district", "geo_region", "lat", "lon", "aliases") if c in summary])
    d = districts().merge(summary, on="district_id", how="left")
    regions = region_names()
    if rate_of:
        num = d.groupby("geo_region")[rate_of[0]].sum(min_count=1)
        den = d.groupby("geo_region")[rate_of[1]].sum(min_count=1)
        reg_val = (num / den.where(den > 0))
    else:
        reg_val = d.groupby("geo_region")[value].sum(min_count=1)
    members = d.groupby("geo_region")["district"].agg(lambda s: " + ".join(s))
    covered = [r for r in regions if r in reg_val.index and pd.notna(reg_val.get(r))]
    uncovered = [r for r in regions if r not in covered]

    fig = go.Figure()
    if uncovered:
        fig.add_trace(go.Choropleth(
            geojson=geojson(), featureidkey="properties.name", locations=uncovered, z=[0] * len(uncovered),
            colorscale=[[0, EMPTY_FILL], [1, EMPTY_FILL]], showscale=False,
            marker_line_color="#ffffff", marker_line_width=1.5,
            hovertemplate="<b>%{location}</b><br>No Nirmaan district here yet<extra></extra>"))
    if covered:
        z = [float(reg_val[r]) for r in covered]
        text = [f"<b>{r}</b> (2016 boundary)<br>Nirmaan districts: {members.get(r, '-')}<br>"
                f"{label}: {show(v)}" for r, v in zip(covered, z)]
        fig.add_trace(go.Choropleth(
            geojson=geojson(), featureidkey="properties.name", locations=covered, z=z, text=text,
            colorscale=TEAL_RAMP, zmin=0, zmax=max(z) if max(z) > 0 else 1,
            marker_line_color=["#131B2B" if selected and selected in members.get(r, "") else "#ffffff"
                               for r in covered],
            marker_line_width=[3 if selected and selected in members.get(r, "") else 1.5 for r in covered],
            colorbar=dict(title=dict(text=label, font=dict(size=11, color=INK_2), side="top"),
                          thickness=10, outlinewidth=0, tickfont=dict(size=10, color=INK_2),
                          tickformat=".0%" if rate_of else ",d",
                          **(dict(orientation="h", x=0.5, xanchor="center", y=-0.02, yanchor="top", len=0.5)
                             if horizontal_scale else dict(len=0.55, x=0.98))),
            hovertemplate="%{text}<extra></extra>"))

    if markers:
        m = d[d[value].notna()].copy() if value in d else d.iloc[0:0]
        if len(m):
            hover = [f"<b>{r.district}</b><br>{label}: {show(getattr(r, value))}" +
                     "".join(f"<br>{lab}: {fmt_cell(getattr(r, col), suppress_below)}"
                             for col, lab in (hover_cols or {}).items())
                     for r in m.itertuples()]
            is_sel = (m["district"] == selected).to_numpy() if selected else np.zeros(len(m), bool)
            fig.add_trace(go.Scattergeo(
                lon=m["lon"], lat=m["lat"], mode="markers+text" if labels else "markers", showlegend=False,
                text=[f"<b>{r.district}</b> {show(getattr(r, value))}" for r in m.itertuples()],
                textposition=[LABEL_POS.get(r.district_id, "top center") for r in m.itertuples()],
                textfont=dict(size=11.5, color=INK, family=FONT, shadow="0 0 3px #fff, 0 0 3px #fff, 0 0 2px #fff"),
                customdata=m["district_id"], hovertext=hover, hoverinfo="text",
                marker=dict(size=np.where(is_sel, 15, 9), color=np.where(is_sel, "#131B2B", "#ffffff"),
                            line=dict(width=np.where(is_sel, 3, 2).tolist(),
                                      color=np.where(is_sel, "#CFEAE0", "#131B2B").tolist()))))

    fig.update_geos(fitbounds="locations", visible=False, projection_type="mercator", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=FONT, color=INK), dragmode=False,
                      hoverlabel=dict(bgcolor="#ffffff", bordercolor="#d8e2e7", font=dict(family=FONT, color=INK)))
    return fig


def fmt_cell(v, suppress_below: int | None = None) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    if suppress_below and float(v).is_integer() and 0 <= v < suppress_below:
        return f"<{suppress_below}"
    if isinstance(v, float) and 0 <= v <= 1 and not float(v).is_integer():
        return f"{v:.0%}"
    if isinstance(v, (int, np.integer)) or (isinstance(v, float) and float(v).is_integer()):
        return f"{int(v):,}"
    return str(v)
