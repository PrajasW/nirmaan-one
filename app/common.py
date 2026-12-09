"""Shared helpers for the Streamlit pages: setup, roles, cached data, chart styling."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from pathways import db  # noqa: E402
from pathways.config import settings  # noqa: E402
from pathways.pipeline import last_run  # noqa: E402

# --------------------------------------------------------------- palette
# Validated with the dataviz skill's validate_palette.js (light mode, adjacent
# pairs): categorical slots 1-4 pass; three sit below 3:1 contrast, so every
# chart carries visible labels or a table view.
PROGRAM_COLORS = {
    "school_adoption": "#257de0",   # blue
    "skilling": "#f47230",          # orange
    "impact_hiring": "#00b894",     # aqua
    "alumni": "#f2a600",            # yellow
}
PROGRAM_LABELS = {"school_adoption": "School Adoption", "skilling": "Skill Development",
                  "impact_hiring": "Impact Hiring", "alumni": "Alumni"}
ORDINAL_BLUE = ["#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#0f4a96"]
DIVERGING = {"pos": "#257de0", "neg": "#ec4647", "mid": "#efefef"}
MUTED = "#c2c2c2"
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

ROLES = {
    "Program / field staff": {"profile", "referrals", "dashboard"},
    "M&E / impact team": {"profile", "referrals", "review", "dashboard", "quality", "run"},
    "Leadership / funder": {"dashboard"},
}


def setup(title: str, icon: str = ":material/hub:") -> None:
    st.set_page_config(page_title=f"{title} · Nirmaan Pathways", page_icon=icon, layout="wide")
    st.markdown(
        """<style>
        [data-testid="stMetricValue"] { font-variant-numeric: normal; }
        .chip { display:inline-block; padding:2px 10px; margin:0 6px 4px 0; border-radius:999px;
                font-size:0.85rem; color:#fff; }
        .muted { color:#666666; }
        .card { border:1px solid rgba(11,11,11,0.10); border-radius:10px; padding:14px 18px; }
        </style>""",
        unsafe_allow_html=True,
    )
    # Widget state is dropped when switching pages, so the choices live in plain keys.
    st.session_state.setdefault("_role", list(ROLES)[0])
    st.session_state.setdefault("_actor", "demo.user")
    with st.sidebar:
        st.selectbox("Viewing as", list(ROLES), index=list(ROLES).index(st.session_state["_role"]),
                     key="role_widget", help="Role-based access: leadership and funders see aggregates only.",
                     on_change=lambda: st.session_state.update(_role=st.session_state["role_widget"]))
        st.text_input("Your name (for the audit trail)", value=st.session_state["_actor"], key="actor_widget",
                      on_change=lambda: st.session_state.update(_actor=st.session_state["actor_widget"]))
        run = safe_last_run()
        if run:
            st.caption(f"Registry built {run['ts'].replace('T', ' ')} from {run['rows']} rows. "
                       f"Data as of {run['as_of']}. Synthetic data only.")


def role() -> str:
    return st.session_state.get("_role", list(ROLES)[0])


def actor() -> str:
    return (st.session_state.get("_actor") or "demo.user").strip() or "demo.user"


def can(capability: str) -> bool:
    return capability in ROLES[role()]


def require(capability: str) -> None:
    if not can(capability):
        st.info(f"This view is not available to **{role()}**. Leadership and funders see the "
                "aggregate Dashboard only; switch role in the sidebar for the demo.", icon=":material/lock:")
        st.stop()


def require_registry() -> dict:
    run = safe_last_run()
    if not run or not db.table_exists("person"):
        st.warning("The registry has not been built yet. Open **Home** and run Pathways first.")
        st.stop()
    return run


# --------------------------------------------------------------- data
@st.cache_data(show_spinner=False)
def _q(sql: str, run_id: str, params: tuple = ()) -> pd.DataFrame:
    return db.query(sql, list(params))


def _registry_unavailable(e: Exception) -> None:
    if isinstance(e, db.RegistryBusy):
        st.warning(str(e), icon=":material/hourglass_top:")
    else:
        st.warning("The registry is missing or out of date. Open **Home** and run Pathways again.",
                   icon=":material/sync_problem:")
    st.stop()


def safe_last_run() -> dict | None:
    try:
        return last_run()
    except (db.RegistryBusy, duckdb.Error) as e:
        _registry_unavailable(e)


def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Cached query, invalidated whenever the registry is rebuilt."""
    run = safe_last_run() or {}
    try:
        return _q(sql, run.get("run_id", "none"), params)
    except (db.RegistryBusy, duckdb.Error) as e:
        _registry_unavailable(e)


def refresh() -> None:
    st.cache_data.clear()


def is_blank(v) -> bool:
    """True for None, NaN, NaT, pd.NA and empty/whitespace strings.

    Values read from DuckDB through pandas come back as NaN (a truthy float) when
    empty, so `value or default` does not work on them.
    """
    if v is None:
        return True
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        return False
    return isinstance(v, str) and v.strip().lower() in {"", "nan", "none", "nat"}


def txt(v, default: str = "-") -> str:
    return default if is_blank(v) else str(v).strip()


def mask_name(name) -> str:
    parts = [w for w in txt(name, "").split() if w[:1].isalpha()]
    return " ".join(w[0].upper() + "." for w in parts) or "-"


def age_from(birth_year, as_of=None) -> str:
    if birth_year is None or pd.isna(birth_year):
        return "age unknown"
    as_of = as_of or settings().as_of
    return f"{as_of.year - int(birth_year)}"


def district_names() -> dict:
    df = pd.read_csv(settings().masters_dir / "districts.csv")
    return dict(zip(df.district_id, df.district))


def school_names() -> dict:
    df = pd.read_csv(settings().masters_dir / "schools.csv")
    return dict(zip(df.school_id, df.school))


def program_chips(programs: str) -> str:
    out = []
    for p in [x for x in str(programs or "").split(",") if x]:
        color = PROGRAM_COLORS.get(p, MUTED)
        ink = "#0b0b0b" if p == "alumni" else "#ffffff"
        out.append(f'<span class="chip" style="background:{color};color:{ink}">{PROGRAM_LABELS.get(p, p)}</span>')
    return "".join(out)


# --------------------------------------------------------------- charts
def style(fig: go.Figure, height: int = 320, legend: bool = False) -> go.Figure:
    fig.update_layout(
        template="none", height=height, font=dict(family=FONT, color=INK, size=13),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        margin=dict(l=10, r=40, t=10 if not legend else 40, b=10), showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=INK_2),
                    traceorder="normal"),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(color=INK, family=FONT), bordercolor=GRID),
        bargap=0.35, bargroupgap=0.08,
    )
    # template "none" turns automargin off, which clips category and tick labels
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2), automargin=True)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2), automargin=True, ticksuffix="  ")
    fig.update_traces(selector=dict(type="bar"), marker_cornerradius=4)
    return fig


def chart(fig: go.Figure, table: pd.DataFrame | None = None, key: str | None = None) -> None:
    """Every chart ships with a table-view twin."""
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)
    if table is not None:
        with st.expander("Table view"):
            st.dataframe(table, hide_index=True, width="stretch")


def do(label: str, fn, *args, **kwargs) -> None:
    """Run a registry-changing action; show failures as a message, refresh on success."""
    try:
        with st.spinner(label):
            fn(*args, **kwargs)
    except Exception as e:  # noqa: BLE001 - shown to the user instead of a traceback
        st.error(f"{label.rstrip('.')} failed: {e}", icon=":material/error:")
        return
    refresh()
    st.rerun()
