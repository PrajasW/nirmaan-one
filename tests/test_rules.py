import datetime as dt
import json

import pandas as pd

from pathways.rules import evaluate_rules, load_rules, merge_referrals

AS_OF = dt.date(2026, 12, 1)


def ev(nid, program, etype, date, **details):
    return {"nirmaan_id": nid, "program": program, "event_type": etype, "event_date": date,
            "title": "", "source_record_id": f"{nid}-src", "details": json.dumps(details)}


def person(nid, birth_year=2006, consent="yes"):
    return {"nirmaan_id": nid, "dob": None, "birth_year": birth_year, "consent_status": consent}


def run(people, events):
    out = evaluate_rules(pd.DataFrame(people), pd.DataFrame(events), load_rules(), AS_OF)
    return set(zip(out["nirmaan_id"], out["rule_id"]))


def test_school_to_skilling_fires_and_stops_after_enrolment():
    leaver = [ev("P1", "school_adoption", "completed", dt.date(2025, 4, 30), exit_class=12)]
    assert ("P1", "school_to_skilling") in run([person("P1")], leaver)
    joined = leaver + [ev("P1", "skilling", "enrolled", dt.date(2025, 7, 1))]
    assert ("P1", "school_to_skilling") not in run([person("P1")], joined)


def test_school_to_skilling_respects_age_and_class():
    leaver = [ev("P1", "school_adoption", "completed", dt.date(2025, 4, 30), exit_class=12)]
    assert run([person("P1", birth_year=1990)], leaver) == set()          # age 36
    class9 = [ev("P2", "school_adoption", "completed", dt.date(2025, 4, 30), exit_class=9)]
    assert run([person("P2")], class9) == set()


def test_dropout_reengagement():
    drop = [ev("P3", "school_adoption", "dropped", dt.date(2025, 3, 15), **{"class": 9})]
    assert ("P3", "dropout_reengagement") in run([person("P3", birth_year=2009)], drop)
    assert run([person("P3", birth_year=2014)], drop) == set()             # age 12


def test_skilling_to_hiring_waits_30_days():
    passed = [ev("P4", "skilling", "milestone", dt.date(2026, 9, 1), assessment="pass", course="Retail")]
    assert ("P4", "skilling_to_hiring") in run([person("P4")], passed)
    recent = [ev("P4", "skilling", "milestone", dt.date(2026, 11, 15), assessment="pass", course="Retail")]
    assert run([person("P4")], recent) == set()
    placed = passed + [ev("P4", "impact_hiring", "placed", dt.date(2026, 10, 1), employer="X")]
    assert ("P4", "skilling_to_hiring") not in run([person("P4")], placed)


def test_placement_retention_and_alumni():
    placed = [ev("P5", "impact_hiring", "placed", dt.date(2026, 6, 1), employer="X")]
    assert ("P5", "placement_retention") in run([person("P5")], placed)
    done3 = placed + [ev("P5", "impact_hiring", "follow-up", dt.date(2026, 9, 1), months=3,
                         follow_up_status="working")]
    assert ("P5", "placement_retention") not in run([person("P5")], done3)
    alum = [ev("P6", "alumni", "milestone", dt.date(2026, 5, 1), employer="X")]
    assert ("P6", "alumni_mentor") in run([person("P6")], alum)


def test_no_referrals_without_consent():
    leaver = [ev("P1", "school_adoption", "completed", dt.date(2025, 4, 30), exit_class=12)]
    assert run([person("P1", consent="no")], leaver) == set()


def test_merge_referrals_keeps_staff_work():
    now = dt.datetime(2026, 12, 1, 9)
    fresh = pd.DataFrame([{"referral_id": "r:P1", "nirmaan_id": "P1", "rule_id": "r", "reason": "x",
                           "owner_team": "T", "due_date": AS_OF}])
    first = merge_referrals(fresh, pd.DataFrame(), now)
    assert first.iloc[0]["status"] == "New"
    first.loc[0, "status"] = "Contacted"
    first.loc[0, "assigned_to"] = "asha"
    again = merge_referrals(fresh, first, now)
    assert again.iloc[0]["status"] == "Contacted" and again.iloc[0]["assigned_to"] == "asha"
    gone = merge_referrals(fresh.iloc[0:0], first, now)       # no longer eligible, but touched
    assert len(gone) == 1 and not gone.iloc[0]["active"]
    untouched = merge_referrals(fresh.iloc[0:0], merge_referrals(fresh, pd.DataFrame(), now), now)
    assert untouched.empty
