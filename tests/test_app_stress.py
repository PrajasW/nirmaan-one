"""Regression tests for the UI flows and edge cases found in the stress review."""
import io
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from pathways import db
from pathways.ingest import SheetError, load_sheet
from pathways.metrics import school_funnel, transition_stats
from pathways.pipeline import (PipelineError, rebuild, run_pipeline, undo_decision, unlink_record,
                               update_referral)
from pathways.search import search_people
from pathways.standardise import school_class

APP = Path(__file__).resolve().parent.parent / "app"


def page(name, role="M&E / impact team", **state):
    at = AppTest.from_file(str(APP / name), default_timeout=180)
    at.session_state["_role"] = role
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def visible_text(at) -> str:
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [str(m.value) for m in at.metric]
    parts += [s.value for s in at.subheader]
    return "\n".join(parts)


def edge_people() -> list[str]:
    """People most likely to break rendering: missing guardian/phone/DOB/surname, opted out, single row."""
    sql = """SELECT nirmaan_id FROM (
               SELECT nirmaan_id, row_number() OVER (PARTITION BY k ORDER BY nirmaan_id) AS rn FROM (
                 SELECT nirmaan_id, 'guardian' AS k FROM person WHERE guardian IS NULL
                 UNION ALL SELECT nirmaan_id, 'phone' FROM person WHERE phone IS NULL
                 UNION ALL SELECT nirmaan_id, 'dob' FROM person WHERE dob IS NULL
                 UNION ALL SELECT nirmaan_id, 'surname' FROM person WHERE surname IS NULL
                 UNION ALL SELECT nirmaan_id, 'gender' FROM person WHERE gender IS NULL
                 UNION ALL SELECT nirmaan_id, 'optout' FROM person WHERE consent_status = 'no'
                 UNION ALL SELECT nirmaan_id, 'single' FROM person WHERE n_records = 1
                 UNION ALL SELECT nirmaan_id, 'multi' FROM person WHERE n_programs = 3))
             WHERE rn <= 4"""
    return sorted(set(db.query(sql)["nirmaan_id"]))


def test_profile_renders_for_edge_people(built):
    ids = edge_people()
    assert len(ids) >= 10
    for nid in ids:
        at = page("pages/1_Profile.py", profile_nid=nid, profile_query="zzzz-no-match")
        assert not at.exception, (nid, [e.value for e in at.exception])
        text = visible_text(at)
        assert " nan" not in text.lower() and "nan " not in text.lower(), (nid, text)


def test_profile_stale_id_shows_message(built):
    at = page("pages/1_Profile.py", profile_nid="NRM-GONE00", profile_query="zzzz-no-match")
    assert not at.exception
    assert any("has changed" in w.value for w in at.warning)


def test_unlink_keeps_person_id_and_undo_restores(built):
    big = db.query("SELECT nirmaan_id FROM person WHERE n_records >= 3 ORDER BY nirmaan_id LIMIT 1").iloc[0, 0]
    rows = db.query("SELECT source_record_id FROM link WHERE nirmaan_id = ? ORDER BY 1", [big])["source_record_id"]
    anchor = rows.iloc[0]                       # the row the ID hash was derived from
    unlink_record(anchor, "tester")
    rest = db.query("SELECT DISTINCT nirmaan_id FROM link WHERE source_record_id IN (SELECT unnest(?))",
                    [list(rows.iloc[1:])])
    assert list(rest["nirmaan_id"]) == [big], "the remaining rows keep the person's ID"
    alone = db.query("SELECT nirmaan_id FROM link WHERE source_record_id = ?", [anchor]).iloc[0, 0]
    assert alone != big

    key = db.query("SELECT pair_key FROM match_review WHERE method = 'unlink' AND "
                   "(source_record_id_l = ? OR source_record_id_r = ?) LIMIT 1", [anchor, anchor]).iloc[0, 0]
    undo_decision(key, "tester")
    assert db.query("SELECT count(*) FROM match_review WHERE method = 'unlink' AND "
                    "(source_record_id_l = ? OR source_record_id_r = ?)", [anchor, anchor]).iloc[0, 0] == 0
    back = db.query("SELECT DISTINCT nirmaan_id FROM link WHERE source_record_id IN (SELECT unnest(?))",
                    [list(rows)])
    assert list(back["nirmaan_id"]) == [big], "undoing the unlink re-joins the whole group under the same ID"


def test_referral_fields_can_be_cleared(built):
    rid = db.query("SELECT referral_id FROM referral WHERE active ORDER BY 1 LIMIT 1").iloc[0, 0]
    update_referral(rid, "tester", assigned_to="asha", notes="call after 5pm")
    update_referral(rid, "tester", assigned_to="", notes="")
    row = db.query("SELECT assigned_to, notes FROM referral WHERE referral_id = ?", [rid]).iloc[0]
    assert pd.isna(row["assigned_to"]) and pd.isna(row["notes"])


def test_referrals_history_with_orphaned_referral(built):
    rid = db.query("SELECT referral_id FROM referral WHERE active ORDER BY 1 LIMIT 1").iloc[0, 0]
    update_referral(rid, "tester", status="Contacted")
    db.execute("UPDATE referral SET nirmaan_id = 'NRM-GONE00', active = FALSE WHERE referral_id = ?", [rid])
    at = page("pages/2_Referrals.py")
    at.toggle[0].set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    rebuild(actor="tester")


def test_referrals_filters_to_empty(built):
    at = page("pages/2_Referrals.py")
    at.multiselect[2].set_value(["Not interested"]).run()
    assert not at.exception


def test_dashboard_every_district_filter(built):
    districts = db.query("SELECT DISTINCT district_id FROM person WHERE district_id IS NOT NULL")["district_id"]
    for d in list(districts) + ["NZB"]:
        at = page("pages/4_Dashboard.py")
        at.multiselect[0].set_value([d]).run()
        assert not at.exception, (d, [e.value for e in at.exception])


def test_dashboard_has_no_names(built):
    at = page("pages/4_Dashboard.py", role="Leadership / funder")
    names = set(db.query("SELECT given_name FROM person WHERE given_name IS NOT NULL")["given_name"].str.title())
    text = visible_text(at)
    assert not any(f" {n} " in f" {text} " for n in names if len(n) > 3)


def test_match_review_until_empty(built):
    for _ in range(60):
        pending = db.query("SELECT count(*) FROM match_review WHERE decision IS NULL").iloc[0, 0]
        if pending == 0:
            break
        at = page("pages/3_Match_Review.py")
        assert not at.exception, [e.value for e in at.exception]
        [b for b in at.button if b.label == "Different people"][0].click().run()
        assert not at.exception, [e.value for e in at.exception]
    at = page("pages/3_Match_Review.py")
    assert not at.exception
    assert any("Nothing to review" in s.value for s in at.success)


def test_metrics_and_search_on_empty_input():
    empty = pd.DataFrame(columns=["nirmaan_id", "program", "event_type", "event_date", "event_id"])
    f = school_funnel(empty)
    assert f["People"].sum() == 0
    t = transition_stats(empty, pd.Timestamp("2026-12-01").date())
    assert t["transition_rate"] is None
    people = pd.DataFrame(columns=["nirmaan_id", "n_programs", "n_records"])
    recs = pd.DataFrame(columns=["nirmaan_id", "given_name", "surname", "phone_std"])
    for qtext in ["", "a", "12", "@@##", "प्रिया", "x" * 500, "+91 98765 43210"]:
        assert search_people(qtext, people, recs).empty


def test_school_class_formats():
    assert [school_class(x) for x in ["Std 10", "Class-10", "10th", "XII", "Class XI", "13", "abc"]] == \
           [10, 10, 10, 12, 11, None, None]


def test_bad_uploads_raise_clear_errors():
    def f(data, name):
        b = io.BytesIO(data)
        b.name = name
        return b
    with pytest.raises(SheetError):
        load_sheet(f(b"", "empty.csv"), "skilling")
    with pytest.raises(SheetError):
        load_sheet(f(b"\n\n", "blank.csv"), "skilling")
    cp = load_sheet(f("Name,Mobile\nRené Rao,9876543210\n".encode("cp1252"), "win.csv"), "skilling")
    assert cp.raw.iloc[0]["Name"] == "René Rao"
    dup = load_sheet(f(b"Name,Name ,Mobile\nA,B,9876543210\n", "dup.csv"), "skilling")
    assert list(dup.raw.columns) == ["Name", "Name (2)", "Mobile"]


def test_single_csv_upload_then_restore(built, project):
    csv = ("Candidate,Phone No,Dist,Age\n"
           "Ravi Kumar,9876543210,Hyderabad,21\nRavi K,98765 43210,Hyd,21\nSita Rao,9123456780,Warangal,19\n")
    b = io.BytesIO(csv.encode())
    b.name = "other_program.csv"
    load = load_sheet(b, "skilling")
    load.mapping = {"Candidate": "full_name", "Phone No": "phone", "Dist": "district", "Age": "age"}
    m = run_pipeline([load])                    # uses the saved model; tiny data is fine for scoring
    assert m["rows"] == 3 and m["accuracy"] is None
    nameless = load_sheet(io.BytesIO(b"Foo,Bar\n1,2\n"), "skilling", filename="x.csv")
    with pytest.raises(PipelineError):
        run_pipeline([nameless])
    run_pipeline(retrain=False)                 # restore the demo registry for the other tests
    assert db.query("SELECT count(*) FROM person").iloc[0, 0] > 100


def test_regression_home_and_pages_after_restore(built):
    for name in ["Home.py", "pages/1_Profile.py", "pages/2_Referrals.py", "pages/3_Match_Review.py",
                 "pages/4_Dashboard.py", "pages/5_Data_Quality.py"]:
        at = page(name)
        assert not at.exception, (name, [e.value for e in at.exception])


def test_stress_round2_backend_edges(built, project):
    from pathways.ingest import ingest
    # semicolon CSV is sniffed; duplicate rows across two sheets of one program get distinct IDs
    semi = load_sheet(io.BytesIO(b"Name;Mobile;Age\nRavi Rao;9876543210;20\n"), "skilling", filename="semi.csv")
    assert list(semi.raw.columns) == ["Name", "Mobile", "Age"]
    twice = ingest([semi, load_sheet(io.BytesIO(b"Name;Mobile;Age\nRavi Rao;9876543210;20\n"), "skilling",
                                     filename="semi.csv")])
    assert twice["source_record_id"].is_unique

    # thresholds are validated in the backend, not only on Home
    with pytest.raises(PipelineError):
        rebuild(auto_link=0.96, review_floor=0.97)

    # a run that raises no referrals at all still completes (empty referral frame)
    load = load_sheet(io.BytesIO(b"Candidate,Phone No\nZed Qux,9000000001\nYan Vex,9000000002\n"),
                      "skilling", filename="tiny.csv")
    load.mapping = {"Candidate": "full_name", "Phone No": "phone"}
    m = run_pipeline([load])
    assert m["referrals_open"] == 0

    # re-estimating on tiny data falls back to the saved model instead of failing
    m = run_pipeline([load], retrain=True)
    assert m["model"]["fallback"]
    run_pipeline(retrain=False)                 # restore the demo registry
    assert db.query("SELECT count(*) FROM person").iloc[0, 0] > 100


def test_fresh_install_small_upload_uses_starter_model(built, project):
    import shutil
    saved = project.model_path.with_suffix(".bak")
    shutil.move(project.model_path, saved)          # simulate a fresh install: no saved model yet
    try:
        load = load_sheet(io.BytesIO(b"Name,Mobile,Age\nRavi Rao,9876543210,20\nRavi R,98765 43210,20\n"
                                     b"Sita Devi,9123456780,19\n"), "skilling", filename="small.csv")
        m = run_pipeline([load], retrain=True)
        assert "starter" in m["model"]["fallback"]
        # the two Ravi rows are found as a likely match: linked, or queued for a reviewer
        found = m["people"] == 2 or m["review_pending"] >= 1
        assert found, m
    finally:
        shutil.move(saved, project.model_path)
        run_pipeline(retrain=False)                 # restore the demo registry
