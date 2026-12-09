"""Reports & analytics: programme performance, transitions between programs, cohorts and districts."""
from __future__ import annotations

import json

import pandas as pd

from pathways.metrics import _events_frame

AREA_LABEL = {"school_adoption": "School Adoption", "skilling": "Skill Development",
              "impact_hiring": "Impact Hiring"}


def _people(ev: pd.DataFrame, program: str, etypes: list[str] | None = None) -> set:
    e = ev[ev["program"] == program]
    if etypes:
        e = e[e["event_type"].isin(etypes)]
    return set(e["nirmaan_id"])


def program_performance(events: pd.DataFrame) -> pd.DataFrame:
    """One row per program area, counting unique people.

    School Adoption and Skill Development: enrolled, completed, dropped out.
    Impact Hiring: placed, still working at 6 months ("completed"), left the job ("dropped").
    """
    ev = _events_frame(events)
    if "details" not in ev:
        ev["details"] = "{}"
    rows = []
    for program, label in AREA_LABEL.items():
        if program == "impact_hiring":
            enrolled = _people(ev, program, ["placed"])
            completed = _people(ev, "alumni", ["milestone"]) & enrolled
            fu = ev[(ev["program"] == program) & (ev["event_type"] == "follow-up")]
            left = fu[fu["details"].fillna("{}").map(
                lambda d: (json.loads(d).get("follow_up_status") or "") not in ("", "working", "not reachable"))]
            dropped = set(left["nirmaan_id"]) - completed
        else:
            enrolled = _people(ev, program)
            completed = _people(ev, program, ["completed"])
            dropped = _people(ev, program, ["dropped"]) - completed
        ongoing = enrolled - completed - dropped
        exited = len(completed) + len(dropped)
        days = None
        if program == "skilling":
            e = ev[ev["program"] == program].copy()
            e["event_date"] = pd.to_datetime(e["event_date"])
            start = e[e["event_type"] == "enrolled"].groupby("nirmaan_id")["event_date"].min()
            end = e[e["event_type"] == "completed"].groupby("nirmaan_id")["event_date"].min()
            d = (end - start.reindex(end.index)).dt.days.dropna()
            days = float(d.median()) if len(d) else None
        rows.append({"program": program, "Program": label, "People": len(enrolled),
                     "Completed": len(completed), "Dropped out": len(dropped), "Ongoing": len(ongoing),
                     "Completion rate": (len(completed) / exited) if exited else None,
                     "Median days to complete": days})
    return pd.DataFrame(rows)


def transitions(events: pd.DataFrame) -> pd.DataFrame:
    """Flows between stages for a Sankey: source, target, people.

    Every person in a stage flows somewhere, so each stage's total matches the number of people who reached it:
    on to the next stage they joined after it started, or to a stage-specific end ("Still in school",
    "Not yet in skilling", "Still in a course", "Not yet placed", "Not yet at 6 months"). People who joined at a
    later stage come in from "Joined at skilling" / "Joined at hiring"."""
    ev = _events_frame(events)
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    first = ev[ev["program"].isin(["school_adoption", "skilling", "impact_hiring"])] \
        .groupby(["nirmaan_id", "program"])["event_date"].min().unstack()
    for c in ("school_adoption", "skilling", "impact_hiring"):
        if c not in first:
            first[c] = pd.NaT
    school_exit = set(ev.loc[(ev["program"] == "school_adoption")
                             & ev["event_type"].isin(["completed", "dropped"]), "nirmaan_id"])
    skill_exit = set(ev.loc[(ev["program"] == "skilling") & ev["event_type"].isin(["completed", "dropped"]),
                            "nirmaan_id"])
    retained = set(ev.loc[ev["program"] == "alumni", "nirmaan_id"])
    S, K, H = "School Adoption", "Skill Development", "Impact Hiring"
    flows: dict[tuple[str, str], int] = {}

    def add(a, b):
        flows[(a, b)] = flows.get((a, b), 0) + 1

    for nid, r in first.iterrows():
        s_, k, h = r["school_adoption"], r["skilling"], r["impact_hiring"]
        if pd.notna(s_):
            if pd.notna(k) and k >= s_:
                add(S, K)
            elif pd.notna(h) and h >= s_:
                add(S, H)
            else:
                add(S, "Not yet in skilling" if nid in school_exit else "Still in school")
        if pd.notna(k):
            if not (pd.notna(s_) and k >= s_):
                add("Joined at skilling", K)
            if pd.notna(h) and h >= k:
                add(K, H)
            else:
                add(K, "Not yet placed" if nid in skill_exit else "Still in a course")
        if pd.notna(h):
            if not ((pd.notna(k) and h >= k) or (pd.notna(s_) and h >= s_ and not (pd.notna(k) and k >= s_))):
                add("Joined at hiring", H)
            add(H, "Still working at 6 months" if nid in retained else "Not yet at 6 months")
    return pd.DataFrame([{"source": a, "target": b, "people": n} for (a, b), n in flows.items()],
                        columns=["source", "target", "people"])


def cohorts(events: pd.DataFrame) -> pd.DataFrame:
    """People by the year Nirmaan first met them and the program area they joined first."""
    ev = _events_frame(events)
    ev = ev[ev["program"].isin(AREA_LABEL)]
    if ev.empty:
        return pd.DataFrame(columns=["Year", "Program", "People"])
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    first = ev.sort_values("event_date").drop_duplicates("nirmaan_id")
    out = first.assign(Year=first["event_date"].dt.year, Program=first["program"].map(AREA_LABEL)) \
        .groupby(["Year", "Program"]).size().reset_index(name="People")
    return out


def district_summary(people: pd.DataFrame, events: pd.DataFrame, referrals: pd.DataFrame,
                     district_ids: list[str]) -> pd.DataFrame:
    """Per district: people reached, by program, multi-program share, placements, eligibility."""
    ev = _events_frame(events)
    placed = set(ev.loc[ev["event_type"] == "placed", "nirmaan_id"])
    alumni = set(ev.loc[ev["program"] == "alumni", "nirmaan_id"])
    ref = referrals if referrals is not None else pd.DataFrame(columns=["nirmaan_id", "status", "active"])
    if "active" in ref:
        ref = ref[ref["active"].fillna(False).astype(bool)]
    rows = []
    for d in district_ids:
        p = people[people["district_id"] == d]
        ids = set(p["nirmaan_id"])
        progs = p["programs"].fillna("")
        r = ref[ref["nirmaan_id"].isin(ids)]
        rows.append({
            "district_id": d, "people": len(p),
            "school_adoption": int(progs.str.contains("school_adoption").sum()),
            "skilling": int(progs.str.contains("skilling").sum()),
            "impact_hiring": int(progs.str.contains("impact_hiring").sum()),
            "multi_program": int((p["n_programs"] >= 2).sum()),
            "placed": len(ids & placed), "retained": len(ids & alumni),
            "eligible": int((r["status"] == "New").sum()) if len(r) else 0,
            "referrals": len(r),
            "enrolled_from_referral": int((r["status"] == "Enrolled").sum()) if len(r) else 0,
        })
    out = pd.DataFrame(rows)
    out["multi_share"] = out["multi_program"] / out["people"].where(out["people"] > 0)
    out["conversion"] = out["enrolled_from_referral"] / out["referrals"].where(out["referrals"] > 0)
    return out
