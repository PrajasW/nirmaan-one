"""End to end on a fresh synthetic dataset (220 people) in a temp folder."""
from pathways import db
from pathways.pipeline import rebuild, record_review, unlink_record, update_referral


def test_linkage_accuracy(built):
    a = built["accuracy"]
    assert a is not None
    assert a["precision"] >= 0.95, a
    assert a["recall"] >= 0.85, a
    assert built["people"] < built["rows"]


def test_every_rule_has_a_table_and_referrals_exist(built):
    assert built["referrals_open"] > 0
    assert db.query("SELECT count(*) AS n FROM rule")["n"].iloc[0] == 5
    assert db.query("SELECT count(*) AS n FROM journey_event")["n"].iloc[0] > built["people"]


def test_showcase_priya_has_full_journey(built):
    p = db.query("SELECT * FROM person WHERE display_name = 'Priya Kothapalli' AND district_id = 'MDL'")
    assert len(p) == 1
    assert p["programs"].iloc[0] == "school_adoption,skilling,impact_hiring"
    types = set(db.query("SELECT program || ':' || event_type AS t FROM journey_event WHERE nirmaan_id = ?",
                         [p["nirmaan_id"].iloc[0]])["t"])
    assert {"school_adoption:completed", "skilling:completed", "impact_hiring:placed", "alumni:milestone"} <= types


def test_opted_out_rows_stay_unlinked(built):
    n = db.query("""SELECT max(cnt) AS m FROM (
                      SELECT l.nirmaan_id, count(*) AS cnt FROM link l JOIN source_record s USING (source_record_id)
                      WHERE s.consent_std = 'no' GROUP BY 1)""")["m"].iloc[0]
    assert n in (None, 1)


def test_review_unlink_and_referral_updates_survive_rebuild(built):
    pending = db.query("SELECT * FROM match_review WHERE decision IS NULL ORDER BY match_probability DESC")
    if len(pending):
        pk, l, r = pending.iloc[0][["pair_key", "source_record_id_l", "source_record_id_r"]]
        record_review(pk, "same", "tester")
        ids = db.query("SELECT DISTINCT nirmaan_id FROM link WHERE source_record_id IN (?, ?)", [l, r])
        assert len(ids) == 1

    big = db.query("SELECT nirmaan_id FROM person WHERE n_records >= 2 LIMIT 1")["nirmaan_id"].iloc[0]
    rid = db.query("SELECT source_record_id FROM link WHERE nirmaan_id = ? ORDER BY 1 LIMIT 1", [big]).iloc[0, 0]
    unlink_record(rid, "tester")
    alone = db.query("SELECT nirmaan_id FROM link WHERE source_record_id = ?", [rid]).iloc[0, 0]
    assert db.query("SELECT count(*) FROM link WHERE nirmaan_id = ?", [alone]).iloc[0, 0] == 1

    ref = db.query("SELECT referral_id FROM referral WHERE active LIMIT 1").iloc[0, 0]
    update_referral(ref, "tester", status="Contacted", assigned_to="asha")
    rebuild(actor="tester")
    after = db.query("SELECT status, assigned_to FROM referral WHERE referral_id = ?", [ref])
    assert tuple(after.iloc[0]) == ("Contacted", "asha")
    actions = set(db.query("SELECT action FROM audit_log")["action"])
    assert {"pipeline_run", "unlink", "referral_update"} <= actions


def test_retrain_learns_from_reviewer_labels(built, project):
    from pathways.pipeline import run_pipeline
    same = db.query("SELECT count(*) FROM match_review WHERE decision = 'same'").iloc[0, 0]
    if same == 0:
        # label one pair the model already linked (two rows of one person) as "same"
        pair = db.query("""SELECT min(source_record_id) AS l, max(source_record_id) AS r FROM link
                           GROUP BY nirmaan_id HAVING count(*) >= 2 ORDER BY 1 LIMIT 1""").iloc[0]
        key, l, r = db.pair_key(pair["l"], pair["r"])
        db.execute("DELETE FROM match_review WHERE pair_key = ?", [key])
        db.execute("INSERT INTO match_review VALUES (?, ?, ?, 0.99, 'same', 'review', 'tester', now(), now())",
                   [key, l, r])
    old = project.min_same_labels_to_retrain
    project.min_same_labels_to_retrain = 1
    try:
        m = run_pipeline(retrain=True)
    finally:
        project.min_same_labels_to_retrain = old
    assert m["model"]["labels_used"] >= 1
    assert m["accuracy"]["precision"] >= 0.95
