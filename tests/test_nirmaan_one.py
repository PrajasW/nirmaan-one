"""Nirmaan One modules: registration, programmes, eligibility actions, reports, the map, and every page."""
import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from pathways import db, pipeline, programmes as P, registry, reports as R
from pathways.config import settings

APP = Path(__file__).resolve().parent.parent / "app"
VIEWS = ["views/dashboard.py", "views/beneficiaries.py", "views/profile.py", "views/programmes.py",
         "views/eligibility.py", "views/reports.py", "views/district_map.py", "views/data_sources.py",
         "views/match_review.py", "views/data_quality.py", "views/settings.py"]
ROLES = ["Programme / field staff", "M&E / impact team", "Leadership / funder"]


def page(name, role="M&E / impact team", **state):
    at = AppTest.from_file(str(APP / name), default_timeout=180)
    at.session_state["_role"] = role
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def a_person_with_rows():
    p = db.query("SELECT p.nirmaan_id, p.display_name, s.f_full_name, s.f_phone, s.district_id, p.birth_year "
                 "FROM person p JOIN link l USING (nirmaan_id) JOIN source_record s USING (source_record_id) "
                 "WHERE s.f_phone IS NOT NULL AND s.consent_std = 'yes' AND p.birth_year IS NOT NULL "
                 "ORDER BY p.nirmaan_id LIMIT 1")
    return p.iloc[0]


# ---------------------------------------------------------------- registration
def test_registration_finds_existing_person_and_links(built):
    p = a_person_with_rows()
    dist = pd.read_csv(settings().masters_dir / "districts.csv").set_index("district_id")["district"]
    form = {"full_name": p["f_full_name"] + "a", "phone": p["f_phone"], "district": dist[p["district_id"]],
            "age": settings().as_of.year - int(p["birth_year"]), "consent": "Yes"}
    cands = registry.find_candidates(form)
    assert len(cands) and cands.iloc[0]["nirmaan_id"] == p["nirmaan_id"]
    assert cands.iloc[0]["match_probability"] > 0.5
    before = int(db.query("SELECT n_records FROM person WHERE nirmaan_id = ?", [p["nirmaan_id"]]).iloc[0, 0])
    nid = registry.register(form, "tester", link_to=p["nirmaan_id"])
    assert nid == p["nirmaan_id"]
    after = int(db.query("SELECT n_records FROM person WHERE nirmaan_id = ?", [nid]).iloc[0, 0])
    assert after == before + 1


def test_registration_new_person_gets_new_id_and_survives_rerun(built):
    form = {"full_name": "Zoya Qadri", "district": "Khammam", "gender": "Female", "age": 19,
            "phone": "9000011122", "consent": "Yes"}
    assert registry.find_candidates(form).empty or registry.find_candidates(form)["match_probability"].max() < 0.5
    n_before = db.query("SELECT count(*) FROM person").iloc[0, 0]
    nid = registry.register(form, "tester")
    assert db.query("SELECT count(*) FROM person").iloc[0, 0] == n_before + 1
    assert db.query("SELECT district_id FROM person WHERE nirmaan_id = ?", [nid]).iloc[0, 0] == "KMM"
    pipeline.run_pipeline(retrain=False)        # a full re-run reads the sheets again: registrations stay
    rid = db.query("SELECT source_record_id FROM source_record WHERE program = 'registration' "
                   "AND f_full_name = 'Zoya Qadri'")
    assert len(rid) == 1
    m = pipeline.last_run()
    assert m["accuracy"] is not None              # registrations don't break scoring against the answer key


def test_registration_validation(built):
    with pytest.raises(registry.RegistrationError):
        registry.register({"full_name": "", "district": "Khammam"}, "tester")
    with pytest.raises(registry.RegistrationError):
        registry.register({"full_name": "A B", "district": "Khammam", "aadhaar_last4": "12345678"}, "tester")
    p = a_person_with_rows()
    with pytest.raises(registry.RegistrationError):   # declined data sharing cannot be linked
        registry.register({"full_name": "Someone", "district": "Khammam", "consent": "No"}, "tester",
                          link_to=p["nirmaan_id"])


# ---------------------------------------------------------------- programmes
def test_programme_completion_raises_skilling_to_hiring(built):
    nid = db.query("SELECT nirmaan_id FROM person WHERE consent_status = 'yes' AND programs NOT LIKE '%impact%' "
                   "ORDER BY nirmaan_id LIMIT 1").iloc[0, 0]
    pid = P.create_programme("Test CRM batch", "skilling", "tester", start_date=dt.date(2026, 1, 5), capacity=5)
    with pytest.raises(P.ProgrammeError):
        P.create_programme("test crm batch", "skilling", "tester")           # names are unique
    [eid] = P.enrol(pid, [nid], "tester", enrolled_on=dt.date(2026, 1, 5))
    assert P.enrol(pid, [nid], "tester") == []                               # already enrolled
    P.update_enrollments(pd.DataFrame([{"enrollment_id": eid, "status": "Completed", "assessment": "pass",
                                        "completed_on": dt.date(2026, 6, 30)}]), "tester")
    ev = db.query("SELECT event_type, details FROM journey_event WHERE source_record_id = ?", [eid])
    assert {"enrolled", "completed", "milestone"} <= set(ev["event_type"])
    assert db.query("SELECT programs FROM person WHERE nirmaan_id = ?", [nid]).iloc[0, 0].count("skilling") == 1
    ref = db.query("SELECT * FROM referral WHERE nirmaan_id = ? AND rule_id = 'skilling_to_hiring' AND active",
                   [nid])
    assert len(ref) == 1 and "Test CRM batch" in ref["reason"].iloc[0]


def test_enrolment_follows_person_through_unlink(built):
    e = P.enrollments().iloc[0]
    owner = e["nirmaan_id"]
    rows = db.query("SELECT source_record_id FROM link WHERE nirmaan_id = ? ORDER BY source_record_id", [owner])
    others = [r for r in rows["source_record_id"] if r != e["anchor_record_id"]]
    if not others:
        pytest.skip("person has a single row")
    pipeline.unlink_record(others[0], "tester")
    now = P.resolve(P.enrollments())
    anchor_owner = db.query("SELECT nirmaan_id FROM link WHERE source_record_id = ?",
                            [e["anchor_record_id"]]).iloc[0, 0]
    assert now.iloc[0]["nirmaan_id"] == anchor_owner
    assert len(db.query("SELECT * FROM journey_event WHERE source_record_id = ? AND nirmaan_id = ?",
                        [e["enrollment_id"], anchor_owner])) > 0


def test_capacity_is_enforced(built):
    pid = P.create_programme("Tiny hiring drive", "impact_hiring", "tester", capacity=1)
    ids = db.query("SELECT nirmaan_id FROM person ORDER BY nirmaan_id LIMIT 2")["nirmaan_id"].tolist()
    with pytest.raises(P.ProgrammeError):
        P.enrol(pid, ids, "tester")


# ---------------------------------------------------------------- reports and map
def test_reports_are_consistent(built):
    ev = db.query("SELECT * FROM journey_event")
    perf = R.program_performance(ev).set_index("program")
    for prog in ["school_adoption", "skilling"]:
        r = perf.loc[prog]
        assert r["Completed"] + r["Dropped out"] + r["Ongoing"] == r["People"]
    flows = R.transitions(ev)
    assert (flows["people"] > 0).all()
    into_skilling = flows.loc[flows["target"] == "Skill Development", "people"].sum()
    skilling_people = ev.loc[ev["program"] == "skilling", "nirmaan_id"].nunique()
    assert into_skilling == skilling_people
    people = db.query("SELECT * FROM person")
    ds = R.district_summary(people, ev, db.query("SELECT * FROM referral"), ["HYD", "KMM"])
    assert ds["people"].sum() == people["district_id"].isin(["HYD", "KMM"]).sum()


def test_geojson_covers_every_district():
    gj = json.loads((settings().masters_dir / "telangana_districts.geojson").read_text())
    regions = {f["properties"]["name"] for f in gj["features"]}
    d = pd.read_csv(settings().masters_dir / "districts.csv")
    assert set(d["geo_region"]) <= regions
    assert d[["lat", "lon"]].notna().all().all()


# ---------------------------------------------------------------- pages
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("name", VIEWS)
def test_every_page_every_role(built, name, role):
    at = page(name, role=role)
    assert not at.exception, (name, role, [e.value for e in at.exception])


def test_router_runs_for_every_role(built):
    for role in ROLES:
        at = page("Home.py", role=role)
        assert not at.exception, (role, [e.value for e in at.exception])


@pytest.mark.parametrize("name", ["views/dashboard.py", "views/reports.py", "views/district_map.py"])
def test_leadership_sees_no_names(built, name):
    at = page(name, role="Leadership / funder")
    names = set(db.query("SELECT display_name FROM person WHERE display_name NOT LIKE '%.%'")["display_name"])
    text = " ".join(str(m.value) for m in at.markdown) + " ".join(str(c.value) for c in at.caption)
    assert not any(n in text for n in names if len(n) > 6), name


def test_map_page_every_metric(built):
    at = page("views/district_map.py")
    for metric in ["Eligible for the next stage", "Placed in a job", "Served by 2+ programmes"]:
        at.session_state["map_metric"] = metric
        at.run()
        assert not at.exception, metric


def test_beneficiaries_search_and_filters(built):
    at = page("views/beneficiaries.py", ben_q="zzzz-nobody", ben_s="Dropped")
    assert not at.exception
    at = page("views/beneficiaries.py", ben_d="Khammam")
    assert not at.exception


def test_eligibility_enrol_next_programme(built):
    ref = db.query("SELECT r.referral_id, r.nirmaan_id, u.target_program FROM referral r JOIN rule u USING (rule_id) "
                   "WHERE r.active AND r.status = 'New' AND r.rule_id = 'school_to_skilling' LIMIT 1")
    if ref.empty:
        pytest.skip("no school-to-skilling referral in this dataset")
    pid = P.create_programme("Bridge skilling batch", "skilling", "tester")
    at = page("views/eligibility.py", next_ref=ref.iloc[0]["referral_id"], next_prog=pid)
    assert not at.exception
    [b for b in at.button if b.label == "Enrol"][0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    r = db.query("SELECT status FROM referral WHERE referral_id = ?", [ref.iloc[0]["referral_id"]])
    assert r.iloc[0, 0] == "Enrolled"
    e = P.resolve(P.enrollments())
    assert ((e["programme_id"] == pid) & (e["referral_id"] == ref.iloc[0]["referral_id"])).any()


def test_profile_shows_nirmaan_one_enrolments(built):
    e = P.resolve(P.enrollments()).iloc[0]
    at = page("views/profile.py", profile_nid=e["nirmaan_id"], profile_query="")
    assert not at.exception
    assert any("Nirmaan One programmes" in m.value for m in at.markdown)
