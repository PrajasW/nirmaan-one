"""Shared helpers for the Streamlit pages: setup, roles, cached data, chart styling."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path(__file__).resolve().parent
for _p in (ROOT, APP):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from pathways import db  # noqa: E402
from pathways.config import settings  # noqa: E402
from pathways.pipeline import last_run  # noqa: E402

import ui  # noqa: E402

# --------------------------------------------------------------- palette
# Brand palette (navy #131B2B, slate #2F4A63, teal #5B91A3, mint #CFEAE0) for the UI.
# Program colours: distinct hues built around the brand teal, validated with the dataviz
# skill's validate_palette.js (light mode, adjacent pairs): all checks pass; coral and
# amber sit below 3:1 contrast, so every chart carries visible labels or a table view.
NAVY, SLATE, TEAL, MINT = "#131B2B", "#2F4A63", "#5B91A3", "#CFEAE0"
PROGRAM_COLORS = {
    "school_adoption": "#1f8db0",   # teal-blue
    "skilling": "#e07a5f",          # coral
    "impact_hiring": "#7a6fcf",     # violet
    "alumni": "#d4a72c",            # amber
}
PROGRAM_LABELS = {"school_adoption": "School Adoption", "skilling": "Skill Development",
                  "impact_hiring": "Impact Hiring", "alumni": "Alumni", "registration": "Nirmaan One registration"}
ORDINAL_TEAL = ["#a3cbd6", "#8fbfcd", "#7fb0c1", "#6aa0b2", "#5B91A3", "#46768e", "#355d76", "#2F4A63"]
ORDINAL_BLUE = ORDINAL_GREEN = ORDINAL_TEAL   # older names: magnitude ramps run teal -> slate
DIVERGING = {"pos": "#1f8db0", "neg": "#d64545", "mid": "#efefef"}
MUTED = "#c2c2c2"
INK, INK_2, GRID, AXIS = "#1c2638", "#5d6b77", "#e8eef1", "#c6d2d9"
FONT = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif'

ROLES = {
    "Programme / field staff": {"profile", "referrals", "dashboard", "register", "programmes", "reports", "map"},
    "M&E / impact team": {"profile", "referrals", "review", "dashboard", "quality", "run", "register",
                          "programmes", "reports", "map", "settings"},
    "Leadership / funder": {"dashboard", "reports", "map"},
}
ROLE_TITLES = {"Programme / field staff": "Field team member", "M&E / impact team": "M&E / impact team",
               "Leadership / funder": "Leadership and funders: aggregates only"}
# KPI card accents: brand colours only (programme colours are kept for programmes)
ACCENT = {"navy": "#131B2B", "slate": "#2F4A63", "teal": "#5B91A3", "mint": "#9fd0cf", "action": "#a45c12"}
PROGRAM_SHORT = {"school_adoption": "School", "skilling": "Skilling", "impact_hiring": "Hiring", "alumni": "Alumni"}
ACTIVE_DAYS = 365   # "active" = any journey event in the last 12 months, everywhere in the app


def active_ids(events: pd.DataFrame, as_of) -> set:
    d = pd.to_datetime(events["event_date"])
    end = pd.Timestamp(as_of)
    return set(events.loc[(d > end - pd.Timedelta(days=ACTIVE_DAYS)) & (d <= end), "nirmaan_id"])


def programme_path(programs: str) -> str:
    return " → ".join(PROGRAM_SHORT.get(x, x) for x in str(programs or "").split(",") if x) or "Not enrolled yet"

# page key -> (file under app/, title, icon, nav section, capability)
PAGES = {
    "dashboard": ("views/dashboard.py", "Dashboard", ":material/space_dashboard:", "Workspace", "dashboard"),
    "beneficiaries": ("views/beneficiaries.py", "Beneficiaries", ":material/groups:", "Workspace", "profile"),
    "profile": ("views/profile.py", "Beneficiary Profile", ":material/person_search:", "Workspace", "profile"),
    "programmes": ("views/programmes.py", "Programmes", ":material/school:", "Workspace", "programmes"),
    "eligibility": ("views/eligibility.py", "Eligibility & Transitions", ":material/fact_check:", "Workspace",
                    "referrals"),
    "reports": ("views/reports.py", "Reports & Analytics", ":material/monitoring:", "Insights", "reports"),
    "map": ("views/district_map.py", "District Map", ":material/map:", "Insights", "map"),
    "data": ("views/data_sources.py", "Data Sources", ":material/upload_file:", "Data", "run"),
    "review": ("views/match_review.py", "Match Review", ":material/join_inner:", "Data", "review"),
    "quality": ("views/data_quality.py", "Data Quality", ":material/rule:", "Data", "quality"),
    "settings": ("views/settings.py", "Settings", ":material/settings:", "Data", "settings"),
}


def setup(title: str, icon: str = ":material/hub:") -> None:
    st.set_page_config(page_title=f"{title} · Nirmaan One", page_icon=icon, layout="wide",
                       initial_sidebar_state="expanded")
    ui.inject_css()
    # Widget state is dropped when switching pages, so the choices live in plain keys.
    st.session_state.setdefault("_role", list(ROLES)[0])
    st.session_state.setdefault("_actor", "demo.user")
    if not st.session_state.get("_routed"):
        sidebar_chrome()   # the router draws it when the app runs as a whole
        sidebar_footer()


def sidebar_chrome() -> None:
    st.session_state.setdefault("_role", list(ROLES)[0])
    st.session_state.setdefault("_actor", "demo.user")
    st.logo(str(APP / "static" / "logo.svg"), size="large", icon_image=str(APP / "static" / "icon.svg"))
    try:   # tables added in later versions (registrations, programmes) appear in older registries too
        db.init_schema()
    except (db.RegistryBusy, duckdb.Error):
        pass


def sidebar_footer() -> None:
    with st.sidebar:
        st.markdown(f'<div class="n1-user">● &nbsp;{ui.esc(actor())}<br><span>'
                    f'{ui.esc(ROLE_TITLES.get(role(), role()))}</span></div>', unsafe_allow_html=True)
        st.selectbox("Viewing as", list(ROLES), index=list(ROLES).index(st.session_state["_role"]),
                     key="role_widget", help="Role-based access: leadership and funders see aggregates only.",
                     on_change=lambda: st.session_state.update(_role=st.session_state["role_widget"]))
        if role() != "Leadership / funder":
            st.text_input("Your name (for the audit trail)", value=st.session_state["_actor"], key="actor_widget",
                          on_change=lambda: st.session_state.update(_actor=st.session_state["actor_widget"]))
        run = safe_last_run()
        if run:
            st.caption(f"Registry built {run['ts'].replace('T', ' ')} from {run['rows']} rows. "
                       f"Data as of {run['as_of']}. Synthetic data only.")


def goto(page: str, **state) -> None:
    """Switch to another page (works under the router; standalone pages just say where to go)."""
    st.session_state.update(state)
    try:
        st.switch_page(PAGES[page][0])
    except Exception:  # noqa: BLE001 - e.g. a single page run on its own in tests
        st.info(f"Open **{PAGES[page][1]}** to continue.")


def nav_link(page: str, label: str | None = None, icon: str | None = None, container=None) -> None:
    """A link to another page; plain text when the page is not available (standalone run, or role)."""
    path, title, picon, _, cap = PAGES[page]
    where = container or st
    if st.session_state.get("_routed") and can(cap):
        try:
            where.page_link(path, label=label or title, icon=icon or picon)
            return
        except Exception:  # noqa: BLE001
            pass
    # no access (or a standalone run in tests): show nothing rather than a dead link


def page_header(title: str, subtitle: str = "") -> None:
    run = safe_last_run() or {}
    ui.header(title, subtitle, run.get("as_of"))


def role() -> str:
    return st.session_state.get("_role", list(ROLES)[0])


def actor() -> str:
    return (st.session_state.get("_actor") or "demo.user").strip() or "demo.user"


def can(capability: str) -> bool:
    return capability in ROLES[role()]


def require(capability: str) -> None:
    if not can(capability):
        st.info(f"This view is not available to **{role()}**. Leadership and funders see the aggregate "
                "Dashboard, Reports and Map only; switch role in the sidebar for the demo.", icon=":material/lock:")
        st.stop()


def require_registry() -> dict:
    run = safe_last_run()
    if not run or not db.table_exists("person"):
        st.warning("The registry has not been built yet. Open **Data Sources** and press **Run Pathways** "
                   "(or run `uv run python -m pathways.pipeline`).", icon=":material/info:")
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
        st.warning("The registry is missing or out of date. Open **Data Sources** and run Pathways again.",
                   icon=":material/sync_problem:")
    st.stop()


def safe_last_run() -> dict | None:
    try:
        return last_run()
    except (db.RegistryBusy, duckdb.Error) as e:
        _registry_unavailable(e)


def data_version() -> str:
    """Changes whenever anyone changes anything: every write (rebuild, registration, programme,
    enrolment, referral, review) leaves an audit_log entry, so caches follow other users' edits too."""
    run = safe_last_run() or {}
    try:
        n, last = db.query("SELECT count(*), max(ts) FROM audit_log").iloc[0]
    except (db.RegistryBusy, duckdb.Error):
        n, last = 0, None
    return f"{run.get('run_id', 'none')}|{n}|{last}"


def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Cached query, invalidated whenever the registry or anything in it changes."""
    try:
        return _q(sql, data_version(), params)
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
        ink = "#1c2638" if p in ("skilling", "alumni") else "#ffffff"   # coral and amber need dark text
        out.append(f'<span class="n1-chipp" style="background:{color};color:{ink}">{PROGRAM_LABELS.get(p, p)}</span>')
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
