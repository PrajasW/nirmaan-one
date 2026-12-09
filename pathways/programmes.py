"""Programme management in Nirmaan One.

A programme is one run of an intervention (a school adopted this year, a skilling
batch, a hiring drive) under one of the three program areas. Staff create programmes,
enrol people and record progress here. Each enrolment becomes events on the person's
journey, so the same eligibility rules fire as for sheet data: completing a skilling
batch with the assessment passed raises "Skilling to hiring" after 30 days unplaced.

Enrolments keep an anchor source row, so they follow the person through merges and
unlinks even when the Nirmaan ID changes.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid

import pandas as pd

from pathways import db

PROGRAM_TYPES = {"school_adoption": "School Adoption", "skilling": "Skill Development",
                 "impact_hiring": "Impact Hiring"}
STATUSES = ["Enrolled", "In progress", "Completed", "Dropped", "Placed"]
# statuses that make sense for each program area
STATUS_FOR = {"school_adoption": ["Enrolled", "In progress", "Completed", "Dropped"],
              "skilling": ["Enrolled", "In progress", "Completed", "Dropped"],
              "impact_hiring": ["Enrolled", "Placed", "Dropped"]}


class ProgrammeError(ValueError):
    pass


def _now() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


def programmes() -> pd.DataFrame:
    db.init_schema()
    return db.query("SELECT * FROM programme ORDER BY created_at DESC, programme_id")


def enrollments() -> pd.DataFrame:
    db.init_schema()
    return db.query("SELECT * FROM enrollment ORDER BY enrolled_on, enrollment_id")


def create_programme(name: str, program: str, actor: str, district_id: str | None = None,
                     centre: str | None = None, start_date: dt.date | None = None,
                     end_date: dt.date | None = None, capacity: int | None = None,
                     description: str | None = None) -> str:
    name = (name or "").strip()
    if not name:
        raise ProgrammeError("Give the programme a name.")
    if program not in PROGRAM_TYPES:
        raise ProgrammeError(f"Unknown program area: {program}")
    if start_date and end_date and end_date < start_date:
        raise ProgrammeError("The end date is before the start date.")
    if capacity is not None and capacity < 1:
        capacity = None
    db.init_schema()
    if not db.query("SELECT 1 FROM programme WHERE lower(name) = lower(?)", [name]).empty:
        raise ProgrammeError(f"A programme called '{name}' already exists.")
    pid = "PRG-" + uuid.uuid4().hex[:6].upper()
    db.execute("INSERT INTO programme VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?, ?)",
               [pid, name, program, district_id, (centre or "").strip() or None, start_date, end_date,
                capacity, (description or "").strip() or None, actor, _now()])
    db.audit(actor, "create_programme", "programme", pid, {"name": name, "program": program})
    return pid


def enrol(programme_id: str, nirmaan_ids: list[str], actor: str, enrolled_on: dt.date | None = None,
          referral_id: str | None = None, rebuild_after: bool = True) -> list[str]:
    """Enrol people in a programme. People already enrolled in it are skipped."""
    from pathways.config import settings
    from pathways.pipeline import rebuild

    prog = db.query("SELECT * FROM programme WHERE programme_id = ?", [programme_id])
    if prog.empty:
        raise ProgrammeError("That programme no longer exists.")
    enrolled_on = enrolled_on or settings().as_of
    current = resolve(enrollments())
    already = set(current.loc[current["programme_id"] == programme_id, "nirmaan_id"])
    cap = prog["capacity"].iloc[0]
    if pd.notna(cap) and len(already) + len(set(nirmaan_ids) - already) > int(cap):
        raise ProgrammeError(f"{prog['name'].iloc[0]} has room for {int(cap)} people "
                             f"({len(already)} enrolled already).")
    link = db.query("SELECT nirmaan_id, min(source_record_id) AS anchor FROM link GROUP BY nirmaan_id")
    anchors = dict(zip(link["nirmaan_id"], link["anchor"]))
    new_ids = []
    now = _now()
    for nid in dict.fromkeys(nirmaan_ids):
        if nid in already:
            continue
        if nid not in anchors:
            raise ProgrammeError(f"{nid} is no longer in the registry; search again.")
        eid = "ENR-" + uuid.uuid4().hex[:8].upper()
        db.execute("INSERT INTO enrollment VALUES (?, ?, ?, ?, ?, 'Enrolled', 0, NULL, NULL, NULL, NULL, NULL, "
                   "NULL, ?, ?, ?)", [eid, programme_id, nid, anchors[nid], enrolled_on, referral_id, actor, now])
        new_ids.append(eid)
    if new_ids:
        db.audit(actor, "enrol", "programme", programme_id, {"enrollments": new_ids, "referral_id": referral_id})
        if rebuild_after:
            rebuild(actor=actor)
    return new_ids


EDITABLE = ["status", "progress", "assessment", "completed_on", "employer", "job_role", "salary", "notes"]


def update_enrollments(changes: pd.DataFrame, actor: str) -> int:
    """Save edited enrolment rows (enrollment_id + any EDITABLE columns), then rebuild."""
    from pathways.pipeline import rebuild

    if changes is None or changes.empty:
        return 0
    now = _now()
    n = 0
    for r in changes.to_dict("records"):
        vals = {}
        for c in EDITABLE:
            if c not in r:
                continue
            v = r[c]
            if v is None or (not isinstance(v, str) and pd.isna(v)) or (isinstance(v, str) and not v.strip()):
                v = None
            vals[c] = v
        status = vals.get("status")
        if status is not None and status not in STATUSES:
            raise ProgrammeError(f"Unknown status: {status}")
        if "progress" in vals and vals["progress"] is not None:
            vals["progress"] = max(0, min(100, int(vals["progress"])))
        if status in ("Completed", "Placed"):
            vals["progress"] = 100
        if "completed_on" in vals and vals["completed_on"] is not None:
            vals["completed_on"] = pd.Timestamp(vals["completed_on"]).date()
        if "salary" in vals and vals["salary"] is not None:
            vals["salary"] = int(vals["salary"])
        if not vals:
            continue
        sets = ", ".join(f"{c} = ?" for c in vals)
        db.execute(f"UPDATE enrollment SET {sets}, updated_by = ?, updated_at = ? WHERE enrollment_id = ?",
                   [*vals.values(), actor, now, r["enrollment_id"]])
        db.audit(actor, "update_enrollment", "enrollment", r["enrollment_id"], vals)
        n += 1
    if n:
        rebuild(actor=actor)
    return n


def resolve(enr: pd.DataFrame, link: pd.DataFrame | None = None) -> pd.DataFrame:
    """Point every enrolment at the person its anchor row belongs to now."""
    if enr is None or enr.empty:
        return enr if enr is not None else pd.DataFrame()
    if link is None:
        link = db.query("SELECT source_record_id, nirmaan_id FROM link") if db.table_exists("link") else None
    if link is None or link.empty:
        return enr
    now = dict(zip(link["source_record_id"], link["nirmaan_id"]))
    enr = enr.copy()
    enr["nirmaan_id"] = [now.get(a, n) for a, n in zip(enr["anchor_record_id"], enr["nirmaan_id"])]
    return enr


def _ev(nid, program, etype, date, title, eid, **details):
    return {"nirmaan_id": nid, "program": program, "event_type": etype, "event_date": date, "title": title,
            "source_record_id": eid, "details": json.dumps({**details, "via": "nirmaan_one"}, default=str)}


def enrollment_events(enr: pd.DataFrame, progs: pd.DataFrame) -> list[dict]:
    """Journey events for enrolments (already resolved to current Nirmaan IDs)."""
    if enr is None or enr.empty or progs is None or progs.empty:
        return []
    from pathways.config import settings
    as_of = settings().as_of
    p = progs.set_index("programme_id")
    out = []
    for r in enr.itertuples():
        if r.programme_id not in p.index:
            continue
        pr = p.loc[r.programme_id]
        program, name = pr["program"], pr["name"]
        centre = pr["centre"] if isinstance(pr["centre"], str) else ""
        start = pd.Timestamp(r.enrolled_on).date()
        done = pd.Timestamp(r.completed_on).date() if pd.notna(r.completed_on) else None
        eid = r.enrollment_id
        base = {"programme_id": r.programme_id, "programme": name}
        if program == "skilling":
            base.update(course=name, centre=centre)
        out.append(_ev(r.nirmaan_id, program, "enrolled", start,
                       f"Enrolled in {name}" + (f" at {centre}" if centre else "") + " (Nirmaan One)", eid, **base))
        status = r.status
        if status == "In progress" and pd.notna(r.progress) and int(r.progress) > 0:
            when = pd.Timestamp(r.updated_at).date() if pd.notna(r.updated_at) else start
            when = min(when, max(start, as_of))   # the registry describes the world as of `as_of`
            out.append(_ev(r.nirmaan_id, program, "milestone", max(when, start),
                           f"{int(r.progress)}% through {name}", eid, progress=int(r.progress), in_progress=True,
                           **base))
        elif status == "Completed":
            when = done or start
            out.append(_ev(r.nirmaan_id, program, "completed", when, f"Completed {name}", eid,
                           assessment=(r.assessment or None) if isinstance(r.assessment, str) else None, **base))
            if program == "skilling" and isinstance(r.assessment, str) and r.assessment.lower() in ("pass", "fail"):
                passed = r.assessment.lower() == "pass"
                out.append(_ev(r.nirmaan_id, program, "milestone", when,
                               (f"Passed assessment: {name}" if passed else f"Did not clear assessment: {name}"),
                               eid, assessment="pass" if passed else "fail", **base))
        elif status == "Dropped":
            out.append(_ev(r.nirmaan_id, program, "dropped", done or start, f"Dropped out of {name}", eid,
                           **base))
        elif status == "Placed":
            employer = r.employer if isinstance(r.employer, str) else name
            role = r.job_role if isinstance(r.job_role, str) else "a new role"
            salary = int(r.salary) if pd.notna(r.salary) else None
            sal = f" (Rs {salary:,}/month)" if salary else ""
            out.append(_ev(r.nirmaan_id, "impact_hiring", "placed", done or start,
                           f"Placed as {role} at {employer}{sal}", eid, employer=employer, job_role=role,
                           salary=salary, joining_date=done or start, **base))
    return out


# --------------------------------------------------------------- catalogue from the sheets
def sheet_programmes(events: pd.DataFrame) -> pd.DataFrame:
    """Programmes as the sheets record them: each school, skilling course x centre, employer.

    Columns: program, name, enrolled, completed, dropped, placed (unique people)."""
    cols = ["program", "name", "enrolled", "completed", "dropped", "placed"]
    if events is None or events.empty:
        return pd.DataFrame(columns=cols)
    ev = events.copy()
    d = ev["details"].map(lambda s: json.loads(s) if isinstance(s, str) else {})
    ev = ev[~d.map(lambda x: x.get("via") == "nirmaan_one")]
    d = d[ev.index]

    def name_of(program, det):
        if program == "school_adoption":
            return det.get("school")
        if program == "skilling":
            c = det.get("centre")
            return f"{det.get('course')} · {c}" if c else det.get("course")
        if program == "impact_hiring":
            return det.get("employer")
        return None

    ev["name"] = [name_of(p, x) for p, x in zip(ev["program"], d)]
    ev = ev[ev["name"].notna() & ev["program"].isin(PROGRAM_TYPES)]
    rows = []
    for (program, name), g in ev.groupby(["program", "name"]):
        people = lambda t: g.loc[g["event_type"] == t, "nirmaan_id"].nunique()  # noqa: E731
        rows.append({"program": program, "name": name,
                     "enrolled": g["nirmaan_id"].nunique() if program == "impact_hiring" else people("enrolled"),
                     "completed": people("completed"), "dropped": people("dropped"), "placed": people("placed")})
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values(["program", "enrolled"], ascending=[True, False]).reset_index(drop=True)
