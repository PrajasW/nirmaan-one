"""Arrange every enrolment, milestone and exit for a person on one timeline."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from pathways.standardise import academic_year_start, parse_date, school_class, to_int

PROGRAM_STAGE = {"school_adoption": 1, "skilling": 2, "impact_hiring": 3, "alumni": 4}
STAGE_LABEL = {"school_adoption": "School Adoption", "skilling": "Skill Development",
               "impact_hiring": "Impact Hiring", "alumni": "Alumni"}


def _s(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _event(nid, program, etype, date, title, rid, **details):
    return {"nirmaan_id": nid, "program": program, "event_type": etype,
            "event_date": date, "title": title, "source_record_id": rid,
            "details": json.dumps(details, default=str)}


def _school_events(g: pd.DataFrame) -> list[dict]:
    rows = []
    for r in g.itertuples():
        y = academic_year_start(r.f_academic_year)
        c = school_class(r.f_class)
        if y is None:
            continue
        rows.append(dict(rid=r.source_record_id, nid=r.nirmaan_id, y=y, c=c,
                         status=_s(r.f_status).lower(), school=_s(r.f_school), school_id=r.school_id))
    if not rows:
        return []
    rows = sorted({(x["y"], x["c"]): x for x in rows}.values(), key=lambda x: (x["y"], x["c"] or 0))
    ev = []
    first = rows[0]
    ev.append(_event(first["nid"], "school_adoption", "enrolled", dt.date(first["y"], 6, 1),
                     f"Joined adopted school in Class {first['c']}: {first['school']}", first["rid"],
                     school=first["school"], school_id=first["school_id"], **{"class": first["c"]}))
    for i, x in enumerate(rows):
        end = dt.date(x["y"] + 1, 4, 30)
        is_last = i == len(rows) - 1
        ay = f"{x['y']}-{(x['y'] + 1) % 100:02d}"
        base = dict(school=x["school"], school_id=x["school_id"], academic_year=ay, **{"class": x["c"]})
        if x["status"].startswith("drop"):
            ev.append(_event(x["nid"], "school_adoption", "dropped", end,
                             f"Dropped out of school in Class {x['c']} ({ay})", x["rid"], **base))
        elif x["status"] == "passed":
            etype = "completed" if is_last else "milestone"
            ev.append(_event(x["nid"], "school_adoption", etype, end,
                             f"Passed Class {x['c']} ({ay})" + (" and left school" if is_last else ""),
                             x["rid"], exit_class=x["c"] if is_last else None, **base))
        elif x["status"] == "continuing":
            ev.append(_event(x["nid"], "school_adoption", "milestone", dt.date(x["y"], 6, 1),
                             f"Studying in Class {x['c']} ({ay})", x["rid"], in_progress=True, **base))
        elif x["status"] == "promoted":
            ev.append(_event(x["nid"], "school_adoption", "milestone", end,
                             f"Completed Class {x['c']} ({ay})", x["rid"], **base))
    return ev


def _skilling_events(g: pd.DataFrame) -> list[dict]:
    ev = []
    seen = set()
    for r in g.itertuples():
        start, end = parse_date(r.f_start_date), parse_date(r.f_end_date)
        course = _s(r.f_course)
        if start is None or (course, start) in seen:  # duplicate data entry of one enrolment
            continue
        seen.add((course, start))
        centre = _s(r.f_centre).replace("Nirmaan Skill Centre - ", "")
        status, assess = _s(r.f_status).lower(), _s(r.f_assessment).lower()
        base = dict(course=course, centre=centre)
        ev.append(_event(r.nirmaan_id, "skilling", "enrolled", start,
                         f"Enrolled in {course}" + (f" at {centre}" if centre else ""), r.source_record_id, **base))
        if status == "completed" and end:
            ev.append(_event(r.nirmaan_id, "skilling", "completed", end, f"Completed {course}",
                             r.source_record_id, assessment=assess or None, **base))
            if assess == "pass":
                ev.append(_event(r.nirmaan_id, "skilling", "milestone", end, f"Passed assessment: {course}",
                                 r.source_record_id, assessment="pass", **base))
            elif assess == "fail":
                ev.append(_event(r.nirmaan_id, "skilling", "milestone", end, f"Did not clear assessment: {course}",
                                 r.source_record_id, assessment="fail", **base))
        elif status == "dropped" and end:
            ev.append(_event(r.nirmaan_id, "skilling", "dropped", end, f"Dropped out of {course}",
                             r.source_record_id, **base))
    return ev


def _hiring_events(g: pd.DataFrame) -> list[dict]:
    ev = []
    for r in g.itertuples():
        join = parse_date(r.f_joining_date)
        if join is None:
            continue
        employer, role = _s(r.f_employer), _s(r.f_job_role)
        salary = to_int(r.f_salary)
        base = dict(employer=employer, job_role=role, salary=salary, joining_date=join)
        sal = f" (Rs {salary:,}/month)" if salary else ""
        ev.append(_event(r.nirmaan_id, "impact_hiring", "placed", join,
                         f"Placed as {role} at {employer}{sal}", r.source_record_id, **base))
        for months, d_col, s_col in [(3, r.f_fu3_date, r.f_fu3_status), (6, r.f_fu6_date, r.f_fu6_status)]:
            d, st = parse_date(d_col), _s(s_col)
            if d:
                ev.append(_event(r.nirmaan_id, "impact_hiring", "follow-up", d,
                                 f"{months}-month follow-up: {st or 'no status'}", r.source_record_id,
                                 months=months, follow_up_status=st.lower(), **base))
                if months == 6 and st.lower() == "working":
                    ev.append(_event(r.nirmaan_id, "alumni", "milestone", d,
                                     f"Retained 6 months at {employer}: now an alumnus", r.source_record_id,
                                     **base))
    return ev


def build_journeys(records: pd.DataFrame, assign: pd.DataFrame, extra: list[dict] | None = None) -> pd.DataFrame:
    """extra: events from outside the sheets (enrolments made in Nirmaan One)."""
    df = records.merge(assign[["source_record_id", "nirmaan_id"]], on="source_record_id")
    events: list[dict] = list(extra or [])
    for (nid, program), g in df.groupby(["nirmaan_id", "program"]):
        if program == "school_adoption":
            events += _school_events(g)
        elif program == "skilling":
            events += _skilling_events(g)
        elif program == "impact_hiring":
            events += _hiring_events(g)
    out = pd.DataFrame(events, columns=["nirmaan_id", "program", "event_type", "event_date", "title",
                                        "source_record_id", "details"])
    if out.empty:
        return out.assign(event_id=pd.Series(dtype=str), stage=pd.Series(dtype=int))
    out["event_date"] = pd.to_datetime(out["event_date"]).dt.date
    out["stage"] = out["program"].map(PROGRAM_STAGE)
    order = {"enrolled": 0, "milestone": 1, "completed": 2, "dropped": 2, "placed": 3, "follow-up": 4}
    out["_o"] = out["event_type"].map(order).fillna(5)
    out = out.sort_values(["nirmaan_id", "event_date", "stage", "_o"]).drop(columns="_o").reset_index(drop=True)
    out["event_id"] = out["nirmaan_id"] + "-E" + out.groupby("nirmaan_id").cumcount().add(1).astype(str).str.zfill(3)
    return out
