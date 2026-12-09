"""Demo activity for the synthetic registry: a few programmes run in Nirmaan One, people enrolled
from referrals, follow-up statuses on referrals, and some app registrations.

    uv run python -m pathways.pipeline --demo-activity

Everything here is synthetic, like the sheets. It runs only once (skipped if programmes exist).
"""
from __future__ import annotations

import datetime as dt
import random

import pandas as pd

from pathways import db
from pathways.config import settings
from pathways.pipeline import rebuild, update_referral
from pathways.programmes import create_programme, enrol, update_enrollments
from pathways.registry import register

ACTOR = "M&E reviewer (demo)"


def seed_demo_activity(seed: int = 11) -> dict:
    db.init_schema()
    if not db.query("SELECT 1 FROM programme LIMIT 1").empty:
        return {"skipped": "programmes already exist"}
    rng = random.Random(seed)
    as_of = settings().as_of
    day = lambda a, b: as_of - dt.timedelta(days=rng.randint(a, b))  # noqa: E731

    p_crm = create_programme("Customer Care batch · Oct 2026 · Kukatpally", "skilling", ACTOR, district_id="MDL",
                             centre="Kukatpally skill centre", start_date=dt.date(2026, 10, 5), capacity=40,
                             description="12-week customer relationship course with spoken English")
    p_dig = create_programme("Digital Literacy batch · Nov 2026 · Nalgonda", "skilling", ACTOR, district_id="NLG",
                             centre="Nalgonda skill centre", start_date=dt.date(2026, 11, 2), capacity=40,
                             description="Computer basics, digital payments and email for school leavers")
    p_hire = create_programme("Hiring drive · Cyberabad Customer Care · Nov 2026", "impact_hiring", ACTOR,
                              district_id="HYD", centre="Cyberabad Customer Care", start_date=dt.date(2026, 11, 3),
                              capacity=25, description="Placement drive for skilling graduates")
    p_school = create_programme("Adopted school 2026-27 · ZPHS Gandipet", "school_adoption", ACTOR,
                                district_id="RRD", centre="ZPHS Gandipet", start_date=dt.date(2026, 6, 12),
                                capacity=120, description="Remedial classes, labs and career guidance")

    refs = db.query("SELECT * FROM referral WHERE active AND status = 'New' ORDER BY referral_id")
    CONTACT_NOTES = {
        "school_to_skilling": ["Called; will visit the centre next week", "Family asked for course details",
                               "Interested in the Customer Care batch"],
        "dropout_reengagement": ["Met at home; open to a bridge course", "Wants an evening batch"],
        "skilling_to_hiring": ["Shared two job openings on WhatsApp", "Interview fixed for next week",
                               "Wants a job close to home"],
        "placement_retention": ["Still at the same employer, salary unchanged", "Working; asked about a promotion",
                                "Switched to a new employer last month"],
        "alumni_mentor": ["Agreed to mentor the Jan batch", "Will speak at the school career day",
                          "Interested, asked for dates"],
    }
    OWNER = {"school_to_skilling": lambda: rng.choice(["Lakshmi (mobiliser)", "Ravi (mobiliser)"]),
             "dropout_reengagement": lambda: rng.choice(["Lakshmi (mobiliser)", "Ravi (mobiliser)"]),
             "skilling_to_hiring": lambda: "Sana (placement)", "placement_retention": lambda: "Sana (placement)",
             "alumni_mentor": lambda: "Kiran (alumni lead)"}
    # spread the due dates the way a real queue looks (some overdue, most in the next weeks)
    for r in refs.itertuples():
        db.execute("UPDATE referral SET due_date = ? WHERE referral_id = ?",
                   [as_of + dt.timedelta(days=rng.randint(-6, 28)), r.referral_id])
    people = db.query("SELECT nirmaan_id, district_id, birth_year, programs FROM person")
    near_hyd = set(people.loc[people["district_id"].isin(["MDL", "HYD", "RRD", "SRD"]), "nirmaan_id"])
    counts = {p_crm: 0, p_dig: 0, p_hire: 0}
    n = {"enrolled": 0, "contacted": 0, "other": 0}

    def outcome(weights):
        return rng.choices(["Enrolled", "Contacted", "Not reachable", "Not interested", "New"], weights)[0]

    for r in refs.itertuples():
        if r.rule_id in ("school_to_skilling", "dropout_reengagement"):
            status = outcome([35, 30, 12, 8, 15])
        elif r.rule_id == "skilling_to_hiring":
            status = outcome([35, 30, 10, 5, 20])
        elif r.rule_id == "placement_retention":
            status = outcome([0, 55, 15, 0, 30])
        else:
            status = outcome([0, 35, 5, 10, 50])
        if status == "New":
            continue
        when = day(5, 55)
        note, enrolled_in = None, None
        if status == "Enrolled":
            if r.rule_id == "skilling_to_hiring":
                enrolled_in = p_hire
            else:
                enrolled_in = p_crm if r.nirmaan_id in near_hyd else p_dig
            if counts[enrolled_in] >= 40:
                status = "Contacted"
                enrolled_in = None
        if enrolled_in:
            enrol(enrolled_in, [r.nirmaan_id], ACTOR, enrolled_on=when, referral_id=r.referral_id,
                  rebuild_after=False)
            counts[enrolled_in] += 1
            note = f"Enrolled on {when:%d %b %Y}"
            n["enrolled"] += 1
        elif status == "Contacted":
            note = rng.choice(CONTACT_NOTES[r.rule_id])
            n["contacted"] += 1
        else:
            note = {"Not reachable": "Phone switched off on two attempts",
                    "Not interested": rng.choice(["Working in the family business", "Moving to another city",
                                                  "Wants to finish the current job first"])}[status]
            n["other"] += 1
        update_referral(r.referral_id, ACTOR, status=status, assigned_to=OWNER[r.rule_id](), notes=note)

    # current school students in the newly adopted school
    young = people[people["programs"].fillna("").str.contains("school_adoption")
                   & (people["district_id"] == "RRD")
                   & (as_of.year - pd.to_numeric(people["birth_year"], errors="coerce") <= 16)]
    pupils = young["nirmaan_id"].head(14).tolist()
    if pupils:
        enrol(p_school, pupils, ACTOR, enrolled_on=dt.date(2026, 6, 12), rebuild_after=False)

    # progress on the app enrolments
    e = db.query("SELECT * FROM enrollment")
    upd = []
    for r in e.itertuples():
        if r.programme_id == p_hire:
            if rng.random() < 0.6:
                upd.append({"enrollment_id": r.enrollment_id, "status": "Placed", "employer": "Cyberabad Customer Care",
                            "job_role": "Customer Care Executive", "salary": rng.choice([14000, 15000, 16500]),
                            "completed_on": day(3, 20)})
        elif r.programme_id == p_crm:
            upd.append({"enrollment_id": r.enrollment_id, "status": "In progress",
                        "progress": rng.choice([40, 50, 60, 70])})
        elif r.programme_id == p_dig:
            upd.append({"enrollment_id": r.enrollment_id, "status": "In progress",
                        "progress": rng.choice([10, 20, 30])})
        else:
            upd.append({"enrollment_id": r.enrollment_id, "status": "In progress", "progress": 45})
    if upd:
        for u in upd:   # update without rebuilding each time
            sets = {k: v for k, v in u.items() if k != "enrollment_id"}
            db.execute(f"UPDATE enrollment SET {', '.join(f'{k} = ?' for k in sets)}, updated_by = ?, "
                       f"updated_at = ? WHERE enrollment_id = ?",
                       [*sets.values(), ACTOR, dt.datetime.combine(day(1, 20), dt.time(10)), u["enrollment_id"]])

    # people registered straight into the app (two new, one who turns out to be known already)
    register({"full_name": "Sravani Mekala", "district": "Hyderabad", "gender": "Female", "age": 17,
              "phone": "9849012345", "guardian_name": "Mekala Ramesh", "consent": "Yes"}, ACTOR,
             rebuild_after=False)
    register({"full_name": "Anil Kumar Banoth", "district": "Khammam", "gender": "Male", "age": 19,
              "phone": "9701234567", "consent": "Yes"}, ACTOR, rebuild_after=False)
    known = db.query("SELECT p.nirmaan_id, coalesce(s.f_full_name, trim(coalesce(s.f_first_name, '') || ' ' || "
                     "coalesce(s.f_last_name, ''))) AS f_full_name, s.f_phone, s.f_district FROM person p "
                     "JOIN link l USING (nirmaan_id) JOIN source_record s USING (source_record_id) "
                     "WHERE p.consent_status = 'yes' AND s.f_phone IS NOT NULL AND s.program = 'skilling' "
                     "ORDER BY p.nirmaan_id LIMIT 1")
    if len(known):
        k = known.iloc[0]
        register({"full_name": k["f_full_name"], "district": k["f_district"] or "Hyderabad", "phone": k["f_phone"],
                  "consent": "Yes"},
                 ACTOR, link_to=k["nirmaan_id"], rebuild_after=False)
    rebuild(actor=ACTOR)
    return {"programmes": 4, "enrolments": len(db.query("SELECT 1 FROM enrollment")), **n}
