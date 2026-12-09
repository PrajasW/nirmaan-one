"""Impact metrics computed from the linked registry (people + journey events)."""
from __future__ import annotations

import datetime as dt

import pandas as pd


EVENT_COLUMNS = ["nirmaan_id", "program", "event_type", "event_date"]


def _events_frame(events: pd.DataFrame) -> pd.DataFrame:
    """A copy with the columns the metrics need, even for an empty or column-less frame."""
    ev = events.copy()
    for c in EVENT_COLUMNS:
        if c not in ev:
            ev[c] = pd.Series(dtype=object)
    return ev


def _first(events: pd.DataFrame, program: str, etypes: list[str]) -> pd.Series:
    e = events[(events["program"] == program) & events["event_type"].isin(etypes)]
    return e.groupby("nirmaan_id")["event_date"].min()


def school_funnel(events: pd.DataFrame) -> pd.DataFrame:
    """Of everyone who was in an adopted school, how far did they get with Nirmaan afterwards?"""
    ev = _events_frame(events)
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    school = set(ev.loc[ev["program"] == "school_adoption", "nirmaan_id"])
    exits = ev[(ev["program"] == "school_adoption") & ev["event_type"].isin(["completed", "dropped"])]
    exit_date = exits.groupby("nirmaan_id")["event_date"].max()

    def after(program, etypes):
        if exit_date.empty:     # nobody has left school (yet, or in this filter)
            return set()
        e = ev[(ev["program"] == program) & ev["event_type"].isin(etypes) & ev["nirmaan_id"].isin(exit_date.index)]
        e = e[e["event_date"] >= pd.to_datetime(e["nirmaan_id"].map(exit_date))]
        return set(e["nirmaan_id"])

    # Each stage is a subset of the one before, so the funnel never widens.
    joined = after("skilling", ["enrolled"])
    completed = after("skilling", ["completed"]) & joined
    placed = after("impact_hiring", ["placed"]) & completed
    retained = after("alumni", ["milestone"]) & placed
    stages = [("In an adopted school", school), ("Left school", set(exit_date.index)),
              ("Joined skilling", joined), ("Completed a course", completed),
              ("Placed after the course", placed), ("Still working at 6 months", retained)]
    base = len(school) or 1
    return pd.DataFrame({"Stage": [s for s, _ in stages], "People": [len(x) for _, x in stages],
                         "Share of school students": [len(x) / base for _, x in stages]})


def transition_stats(events: pd.DataFrame, as_of: dt.date, window_days: int = 183) -> dict:
    ev = _events_frame(events)
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    leave = ev[(ev["program"] == "school_adoption") & ev["event_type"].isin(["completed", "dropped"])]
    leave = leave.groupby("nirmaan_id")["event_date"].max()
    enrol = ev[(ev["program"] == "skilling") & (ev["event_type"] == "enrolled")]
    gaps = []
    for nid, d in leave.items():
        later = enrol.loc[(enrol["nirmaan_id"] == nid) & (enrol["event_date"] >= d), "event_date"]
        gaps.append({"nirmaan_id": nid, "exit": d, "days": (later.min() - d).days if len(later) else None})
    gaps = pd.DataFrame(gaps, columns=["nirmaan_id", "exit", "days"])
    eligible = gaps[gaps["exit"] <= pd.Timestamp(as_of) - pd.Timedelta(days=window_days)]
    within = eligible["days"].notna() & (eligible["days"] <= window_days)
    done = ev[(ev["program"] == "skilling") & (ev["event_type"] == "completed")]
    placed = ev[(ev["program"] == "impact_hiring") & (ev["event_type"] == "placed")]
    p_gaps = []
    for nid, g in done.groupby("nirmaan_id"):
        d = g["event_date"].min()
        later = placed.loc[(placed["nirmaan_id"] == nid) & (placed["event_date"] >= d), "event_date"]
        if len(later):
            p_gaps.append((later.min() - d).days)
    return {
        "leavers_measurable": int(len(eligible)),
        "transition_rate": float(within.mean()) if len(eligible) else None,
        "median_days_exit_to_skilling": float(gaps["days"].dropna().median()) if gaps["days"].notna().any() else None,
        "median_days_course_to_job": float(pd.Series(p_gaps).median()) if p_gaps else None,
        "exit_to_skilling_days": gaps["days"].dropna().astype(int).tolist(),
    }


def program_reach(records: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    df = records[["source_record_id", "program"]].merge(links[["source_record_id", "nirmaan_id"]], on="source_record_id")
    g = df.groupby("program").agg(Rows=("source_record_id", "size"), People=("nirmaan_id", "nunique"))
    return g.reset_index()
