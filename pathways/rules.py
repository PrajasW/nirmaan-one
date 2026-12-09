"""Eligibility rules: check every journey and raise referrals for the next stage."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Callable

import pandas as pd
import yaml

from pathways.config import CONFIG_DIR

REFERRAL_STATUSES = ["New", "Contacted", "Enrolled", "Not interested", "Not reachable"]
CLOSED_STATUSES = {"Enrolled", "Not interested"}


@dataclass
class Rule:
    id: str
    name: str
    description: str
    check: str
    params: dict
    target_program: str
    owner_team: str
    due_days: int
    active: bool = True


def load_rules(path=None) -> list[Rule]:
    raw = yaml.safe_load(((path or CONFIG_DIR / "rules.yaml")).read_text())
    return [Rule(**r) for r in raw["rules"]]


def rules_frame(rules: list[Rule]) -> pd.DataFrame:
    return pd.DataFrame([{
        "rule_id": r.id, "name": r.name, "description": r.description, "check_fn": r.check,
        "params": json.dumps(r.params), "target_program": r.target_program,
        "owner_team": r.owner_team, "due_days": r.due_days, "active": r.active} for r in rules])


# --------------------------------------------------------------- journey view
@dataclass
class Journey:
    person: dict
    events: pd.DataFrame  # this person's events, sorted by date
    as_of: dt.date

    @property
    def age(self) -> int | None:
        dob, by = self.person.get("dob"), self.person.get("birth_year")
        if isinstance(dob, str) and dob:
            d = dt.date.fromisoformat(str(dob))
            return self.as_of.year - d.year - ((self.as_of.month, self.as_of.day) < (d.month, d.day))
        if by is not None and not pd.isna(by):
            return self.as_of.year - int(by)
        return None

    def of(self, program: str | None = None, etype: str | None = None) -> pd.DataFrame:
        e = self.events
        if program:
            e = e[e["program"] == program]
        if etype:
            e = e[e["event_type"] == etype]
        return e

    def detail(self, row, key):
        return json.loads(row["details"]).get(key)


def _months_ago(as_of: dt.date, months: int) -> dt.date:
    return as_of - dt.timedelta(days=int(months * 30.44))


def _fmt(d) -> str:
    return pd.Timestamp(d).strftime("%d %b %Y")


# --------------------------------------------------------------- checks
# Each check returns a reason string when the person qualifies, else None.

def school_to_skilling(j: Journey, p: dict) -> str | None:
    exits = j.of("school_adoption", "completed")
    if exits.empty:
        return None
    last = exits.iloc[-1]
    cls = j.detail(last, "exit_class")
    if cls not in p["exit_classes"] or last["event_date"] < _months_ago(j.as_of, p["lookback_months"]):
        return None
    age = j.age
    if age is None or not (p["age_min"] <= age <= p["age_max"]):
        return None
    later = j.of("skilling", "enrolled")
    if (later["event_date"] >= last["event_date"]).any():
        return None
    return (f"Left School Adoption after passing Class {cls} on {_fmt(last['event_date'])}, "
            f"age {age}, not yet in skilling")


def dropout_reengagement(j: Journey, p: dict) -> str | None:
    drops = j.of("school_adoption", "dropped")
    if drops.empty:
        return None
    last = drops.iloc[-1]
    if last["event_date"] < _months_ago(j.as_of, p["lookback_months"]):
        return None
    age = j.age
    if age is None or age < p["age_min"]:
        return None
    if (j.of("skilling", "enrolled")["event_date"] >= last["event_date"]).any():
        return None
    return (f"Dropped out of school in Class {j.detail(last, 'class')} ({_fmt(last['event_date'])}), "
            f"age {age}, not in any skilling or bridge course")


def skilling_to_hiring(j: Journey, p: dict) -> str | None:
    passed = j.of("skilling", "milestone")
    passed = passed[passed["details"].str.contains('"assessment": "pass"')]
    if passed.empty:
        return None
    last = passed.iloc[-1]
    done = last["event_date"]
    if done < _months_ago(j.as_of, p["lookback_months"]):
        return None
    waited = (j.as_of - done).days
    if waited <= p["days_without_placement"]:
        return None
    if (j.of("impact_hiring", "placed")["event_date"] >= done).any():
        return None
    return (f"Passed {j.detail(last, 'course')} on {_fmt(done)}; not placed after {waited} days")


def placement_retention(j: Journey, p: dict) -> str | None:
    placed = j.of("impact_hiring", "placed")
    if placed.empty:
        return None
    last = placed.iloc[-1]
    join = last["event_date"]
    if join < _months_ago(j.as_of, p["lookback_months"]):
        return None
    fus = j.of("impact_hiring", "follow-up")
    fus = fus[fus["source_record_id"] == last["source_record_id"]]
    # a follow-up row with a blank status still counts as "followed up, status unknown"
    done = {json.loads(d).get("months"): (json.loads(d).get("follow_up_status") or None) for d in fus["details"]}
    employer = j.detail(last, "employer")
    for months in (3, 6):
        due = join + dt.timedelta(days=int(months * 30.44))
        if due + dt.timedelta(days=p["grace_days"]) > j.as_of:
            break
        if months not in done:
            if months == 6 and done.get(3) not in (None, "working", "not reachable"):
                break  # already left; no 6-month retention call
            return (f"Placed at {employer} on {_fmt(join)}; {months}-month follow-up was due "
                    f"{_fmt(due)} and is not recorded")
    return None


def alumni_mentor(j: Journey, p: dict) -> str | None:
    alum = j.of("alumni", "milestone")
    if alum.empty:
        return None
    last = alum.iloc[-1]
    if last["event_date"] < _months_ago(j.as_of, p["lookback_months"]):
        return None
    return (f"Still working at {j.detail(last, 'employer')} at the 6-month follow-up "
            f"({_fmt(last['event_date'])}); invite to mentor the next cohort")


CHECKS: dict[str, Callable[[Journey, dict], str | None]] = {
    "school_to_skilling": school_to_skilling,
    "dropout_reengagement": dropout_reengagement,
    "skilling_to_hiring": skilling_to_hiring,
    "placement_retention": placement_retention,
    "alumni_mentor": alumni_mentor,
}


def evaluate_rules(people: pd.DataFrame, events: pd.DataFrame, rules: list[Rule],
                   as_of: dt.date) -> pd.DataFrame:
    """Every (person, rule) match as a fresh referral row."""
    by_person = {nid: g for nid, g in events.groupby("nirmaan_id")}
    out = []
    for person in people.to_dict("records"):
        if person.get("consent_status") == "no":
            continue  # declined cross-program sharing: no cross-team referrals
        ev = by_person.get(person["nirmaan_id"])
        if ev is None:
            continue
        j = Journey(person, ev, as_of)
        for r in rules:
            if not r.active:
                continue
            reason = CHECKS[r.check](j, r.params)
            if reason:
                out.append({
                    "referral_id": f"{r.id}:{person['nirmaan_id']}",
                    "nirmaan_id": person["nirmaan_id"], "rule_id": r.id, "reason": reason,
                    "owner_team": r.owner_team,
                    "due_date": as_of + dt.timedelta(days=r.due_days),
                })
    return pd.DataFrame(out, columns=["referral_id", "nirmaan_id", "rule_id", "reason", "owner_team", "due_date"])


def merge_referrals(fresh: pd.DataFrame, existing: pd.DataFrame, now: dt.datetime) -> pd.DataFrame:
    """Keep what staff did (status, owner, notes) across re-runs.

    Still-eligible referrals keep their history. Referrals that no longer match
    are dropped if nobody touched them, and kept as inactive history otherwise.
    """
    cols = ["referral_id", "nirmaan_id", "rule_id", "reason", "owner_team", "assigned_to", "status",
            "due_date", "created_at", "updated_at", "closed_at", "notes", "active"]
    old = existing.set_index("referral_id") if len(existing) else pd.DataFrame(columns=cols).set_index("referral_id")
    rows = []
    for f in fresh.to_dict("records"):
        if f["referral_id"] in old.index:
            o = old.loc[f["referral_id"]]
            rows.append({**f, "assigned_to": o["assigned_to"], "status": o["status"],
                         "due_date": o["due_date"] if pd.notna(o["due_date"]) else f["due_date"],
                         "created_at": o["created_at"], "updated_at": o["updated_at"],
                         "closed_at": o["closed_at"], "notes": o["notes"], "active": True})
        else:
            rows.append({**f, "assigned_to": None, "status": "New", "created_at": now, "updated_at": now,
                         "closed_at": None, "notes": None, "active": True})
    fresh_ids = set(fresh["referral_id"])
    for rid, o in old.iterrows():
        if rid not in fresh_ids and o["status"] != "New":
            rows.append({"referral_id": rid, **{c: o[c] for c in cols if c not in ("referral_id", "active")},
                         "active": False})
    out = pd.DataFrame(rows, columns=cols)
    for c in ("created_at", "updated_at", "closed_at"):
        out[c] = pd.to_datetime(out[c])
    out["due_date"] = pd.to_datetime(out["due_date"]).dt.date
    out["active"] = out["active"].fillna(False).astype(bool)   # typed even when there are no referrals
    return out
