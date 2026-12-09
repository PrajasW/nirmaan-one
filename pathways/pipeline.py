"""Run Nirmaan Pathways end to end.

    uv run python -m pathways.pipeline            # use the saved model if there is one
    uv run python -m pathways.pipeline --retrain  # re-estimate the model (uses reviewer labels)
    uv run python -m pathways.pipeline --demo-activity  # plus synthetic programmes, enrolments and follow-ups

ingest -> standardise -> match (Splink) -> cluster -> person registry -> journeys
-> eligibility rules -> referrals -> accuracy against the answer key.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
import uuid

import pandas as pd

from pathways import db
from pathways.clustering import carry_forward_ids, cluster, exclusive_keys, master_records
from pathways.config import settings
from pathways.evaluate import evaluate
from pathways.registry import registration_records
from pathways.ingest import SheetLoad, ingest, load_default_sheets
from pathways.journey import build_journeys
from pathways.matching import run_matching
from pathways.programmes import enrollment_events, resolve as resolve_enrollments
from pathways.rules import evaluate_rules, load_rules, merge_referrals, rules_frame


class PipelineError(Exception):
    """A problem with the input data, worded for the person who uploaded it."""


def _decisions() -> pd.DataFrame:
    return db.query("SELECT source_record_id_l, source_record_id_r, decision, method FROM match_review "
                    "WHERE decision IS NOT NULL")


def _same_labels() -> pd.DataFrame:
    return db.query("SELECT source_record_id_l, source_record_id_r FROM match_review WHERE decision = 'same'")


def last_run() -> dict | None:
    if not db.table_exists("run_log"):
        return None
    r = db.query("SELECT metrics FROM run_log ORDER BY ts DESC LIMIT 1")
    return json.loads(r["metrics"].iloc[0]) if len(r) else None


def run_pipeline(loads: list[SheetLoad] | None = None, retrain: bool = False,
                 auto_link: float | None = None, review_floor: float | None = None,
                 actor: str = "system") -> dict:
    s = settings()
    t0 = time.time()
    db.init_schema()
    loads = loads if loads is not None else load_default_sheets()
    loads = [l for l in loads if len(l.raw)]
    if not loads:
        raise PipelineError(f"No program rows to process. Upload at least one sheet with data rows, "
                            f"or generate demo data (sheets are read from {s.raw_dir}).")
    records = ingest(loads)
    regs = registration_records()   # people registered in the app are matched like any sheet row
    if len(regs):
        records = pd.concat([records, regs], ignore_index=True)
    sheets = [l.source_sheet for l in loads]
    return _match_and_rebuild(records, retrain, auto_link, review_floor, actor, t0, sheets, action="pipeline_run")


def rematch(retrain: bool = True, actor: str = "system") -> dict:
    """Re-score the rows already in the registry (e.g. to learn from review decisions)
    without re-reading any sheets, so an uploaded registry is never swapped for demo data."""
    if not db.table_exists("source_record"):
        raise PipelineError("The registry has not been built yet.")
    records = db.query("SELECT * FROM source_record")
    prev = last_run() or {}
    return _match_and_rebuild(records, retrain, None, None, actor, time.time(), prev.get("sheets", []),
                              action="rematch")


def _match_and_rebuild(records, retrain, auto_link, review_floor, actor, t0, sheets, action) -> dict:
    s = settings()
    named = records["given_name"].notna().sum() if "given_name" in records else 0
    if named == 0:
        raise PipelineError("No names were found in these sheets. Check the column mapping: at least one "
                            "column must map to full_name or first_name.")
    labels = None
    if retrain:
        same = _same_labels()
        if len(same) >= s.min_same_labels_to_retrain:
            labels = same
    try:
        pred, model_info = run_matching(records, retrain=retrain, labels=labels)
    except Exception as e:  # Splink raises on degenerate data (too few rows / no comparable pairs)
        raise PipelineError(f"The match model could not be {'trained' if retrain or not s.model_path.exists() else 'applied'} "
                            f"on these {len(records)} rows ({type(e).__name__}: {str(e)[:200]}). "
                            "Matching needs more rows, or more identity columns mapped (name, DOB/age, phone).") from e

    db.replace_tables({"source_record": records, "match_candidate": pred})
    db.audit(actor, action, "pipeline", "-", {"sheets": sheets, "retrain": retrain, **model_info})
    return rebuild(auto_link=auto_link, review_floor=review_floor, actor=actor,
                   model_info=model_info, t0=t0, sheets=sheets)


def rebuild(auto_link: float | None = None, review_floor: float | None = None, actor: str = "system",
            model_info: dict | None = None, t0: float | None = None, sheets: list[str] | None = None) -> dict:
    """Re-cluster from stored match scores and reviewer decisions, then rebuild
    people, journeys and referrals. Fast: Splink does not run again."""
    s = settings()
    t0 = t0 or time.time()
    db.init_schema()
    prev = last_run() or {}
    auto_link = auto_link if auto_link is not None else prev.get("auto_link", s.auto_link)
    review_floor = review_floor if review_floor is not None else prev.get("review_floor", s.review_floor)
    model_info = model_info or prev.get("model", {})
    sheets = sheets or prev.get("sheets", [])
    if not (0.0 < review_floor < auto_link <= 1.0):
        raise PipelineError(f"Thresholds must satisfy 0 < review ({review_floor}) < auto-link ({auto_link}) <= 1.")

    records = db.query("SELECT * FROM source_record")
    pred = db.query("SELECT * FROM match_candidate")
    assign, queue = cluster(records["source_record_id"].tolist(), pred, _decisions(),
                            auto_link, review_floor, exclusive=exclusive_keys(records))
    if db.table_exists("link"):
        prev_link = db.query("SELECT source_record_id, nirmaan_id FROM link")
        assign = carry_forward_ids(assign, dict(zip(prev_link["source_record_id"], prev_link["nirmaan_id"])))
    people = master_records(records, assign)
    # enrolments made in the app follow their anchor row to whoever it belongs to now
    progs = db.query("SELECT * FROM programme")
    enr = resolve_enrollments(db.query("SELECT * FROM enrollment"), assign)
    events = build_journeys(records, assign, enrollment_events(enr, progs))
    people = _with_event_programs(people, events)

    link = assign.rename(columns={})
    link["reviewed_by"] = None
    reviewed = db.query("SELECT source_record_id_l, source_record_id_r, reviewed_by FROM match_review "
                        "WHERE decision = 'same'")
    by_rec = {}
    for r in reviewed.itertuples():
        by_rec[r.source_record_id_l] = r.reviewed_by
        by_rec[r.source_record_id_r] = r.reviewed_by
    link.loc[link["method"] == "reviewed", "reviewed_by"] = link["source_record_id"].map(by_rec)
    link["linked_at"] = dt.datetime.now().replace(microsecond=0)

    rules = load_rules()
    fresh = evaluate_rules(people, events, rules, s.as_of)
    existing = db.query("SELECT * FROM referral")
    referrals = merge_referrals(fresh, existing, dt.datetime.now().replace(microsecond=0))

    # pending review queue: add new pairs, drop pairs that no longer need a look
    now = dt.datetime.now().replace(microsecond=0)
    q = queue.assign(pair_key=queue["source_record_id_l"] + "|" + queue["source_record_id_r"])
    existing_q = db.query("SELECT * FROM match_review")
    decided = existing_q[existing_q["decision"].notna()]
    pending = pd.DataFrame({
        "pair_key": q["pair_key"], "source_record_id_l": q["source_record_id_l"],
        "source_record_id_r": q["source_record_id_r"], "match_probability": q["match_probability"],
        "decision": None, "method": "review", "reviewed_by": None, "reviewed_at": pd.NaT,
        "queued_at": now})
    old_pending = dict(zip(existing_q.loc[existing_q["decision"].isna(), "pair_key"],
                           existing_q.loc[existing_q["decision"].isna(), "queued_at"]))
    pending["queued_at"] = [old_pending.get(k, now) for k in pending["pair_key"]]
    match_review = pd.concat([decided, pending[~pending["pair_key"].isin(decided["pair_key"])]],
                             ignore_index=True)
    match_review["reviewed_at"] = pd.to_datetime(match_review["reviewed_at"])
    match_review["queued_at"] = pd.to_datetime(match_review["queued_at"])
    match_review["decision"] = match_review["decision"].astype(object)

    # one transaction, so other sessions never see people from one build and links from another
    db.replace_tables({"person": people, "link": link, "journey_event": events, "rule": rules_frame(rules)},
                      keep_schema={"referral": referrals, "match_review": match_review, "enrollment": enr})

    accuracy = evaluate(records, assign, s.answer_key)
    metrics = {
        "run_id": uuid.uuid4().hex[:8],
        "ts": dt.datetime.now().isoformat(timespec="seconds"),
        "as_of": s.as_of.isoformat(),
        "sheets": sheets,
        "auto_link": auto_link, "review_floor": review_floor,
        "rows": int(len(records)),
        "rows_by_program": records.groupby("program").size().to_dict(),
        "people": int(len(people)),
        "multi_program_people": int((people["n_programs"] >= 2).sum()),
        "pairs_scored": int(len(pred)),
        "auto_links": int((assign["method"] == "auto").sum()),
        "review_pending": int(len(pending)),
        "review_decided": int(len(decided)),
        "referrals_open": int((referrals["active"].astype(bool) & (referrals["status"] == "New")).sum()),
        "referrals_by_rule": referrals[referrals["active"].astype(bool)].groupby("rule_id").size().to_dict(),
        "accuracy": accuracy,
        "model": model_info,
        "seconds": round(time.time() - t0, 1),
    }
    db.execute("INSERT INTO run_log VALUES (?, ?, ?)", [metrics["run_id"], dt.datetime.now(), json.dumps(metrics)])
    return metrics


def _with_event_programs(people: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Add program areas a person joined through the app to their program list."""
    if events.empty or people.empty:
        return people
    order = ["school_adoption", "skilling", "impact_hiring"]
    by_person = events[events["program"].isin(order)].groupby("nirmaan_id")["program"].agg(set).to_dict()
    progs = []
    for nid, current in zip(people["nirmaan_id"], people["programs"]):
        allp = set(filter(None, str(current or "").split(","))) | by_person.get(nid, set())
        progs.append(",".join(p for p in order if p in allp))
    return people.assign(programs=progs, n_programs=[len([x for x in p.split(",") if x]) for p in progs])


# --------------------------------------------------------------- human actions
def record_review(pair_key: str, decision: str, actor: str) -> dict:
    assert decision in ("same", "different")
    db.execute("UPDATE match_review SET decision = ?, reviewed_by = ?, reviewed_at = ?, method = 'review' "
               "WHERE pair_key = ?", [decision, actor, dt.datetime.now(), pair_key])
    db.audit(actor, f"review_{decision}", "match_review", pair_key)
    return rebuild(actor=actor)


def undo_decision(pair_key: str, actor: str) -> dict:
    """Reopen a review decision. An unlink wrote one 'different' pair per other row in the
    group, all with the same timestamp, so undoing it removes the whole set."""
    row = db.query("SELECT * FROM match_review WHERE pair_key = ?", [pair_key])
    if row.empty:
        raise KeyError(pair_key)
    r = row.iloc[0]
    if r["method"] == "unlink":
        db.execute("DELETE FROM match_review WHERE method = 'unlink' AND reviewed_at = ? AND reviewed_by "
                   "IS NOT DISTINCT FROM ?", [r["reviewed_at"], r["reviewed_by"]])
    else:
        db.execute("UPDATE match_review SET decision = NULL, reviewed_by = NULL, reviewed_at = NULL "
                   "WHERE pair_key = ?", [pair_key])
    db.audit(actor, "review_undo", "match_review", pair_key, {"method": r["method"]})
    return rebuild(actor=actor)


def unlink_record(source_record_id: str, actor: str) -> dict:
    """Detach one source row from its person: marked different from every other row in the group."""
    nid = db.query("SELECT nirmaan_id FROM link WHERE source_record_id = ?", [source_record_id])
    if nid.empty:
        raise KeyError(source_record_id)
    others = db.query("SELECT source_record_id FROM link WHERE nirmaan_id = ? AND source_record_id <> ?",
                      [nid["nirmaan_id"].iloc[0], source_record_id])["source_record_id"]
    now = dt.datetime.now()
    for o in others:
        key, l, r = db.pair_key(source_record_id, o)
        db.execute("DELETE FROM match_review WHERE pair_key = ?", [key])
        db.execute("INSERT INTO match_review VALUES (?, ?, ?, NULL, 'different', 'unlink', ?, ?, ?)",
                   [key, l, r, actor, now, now])
    db.audit(actor, "unlink", "source_record", source_record_id, {"from": nid["nirmaan_id"].iloc[0]})
    return rebuild(actor=actor)


def update_referral(referral_id: str, actor: str, status: str | None = None,
                    assigned_to: str | None = None, notes: str | None = None) -> None:
    from pathways.rules import CLOSED_STATUSES, REFERRAL_STATUSES
    cur = db.query("SELECT * FROM referral WHERE referral_id = ?", [referral_id])
    if cur.empty:
        raise KeyError(referral_id)
    now = dt.datetime.now()
    changes = {}
    if status is not None and status != cur["status"].iloc[0]:
        assert status in REFERRAL_STATUSES
        changes["status"] = status
        changes["closed_at"] = now if status in CLOSED_STATUSES else None
    def _s(v):
        return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)

    if assigned_to is not None and _s(assigned_to) != _s(cur["assigned_to"].iloc[0]):
        changes["assigned_to"] = _s(assigned_to) or None
    if notes is not None and _s(notes) != _s(cur["notes"].iloc[0]):
        changes["notes"] = _s(notes) or None
    if not changes:
        return
    changes["updated_at"] = now
    sets = ", ".join(f"{k} = ?" for k in changes)
    db.execute(f"UPDATE referral SET {sets} WHERE referral_id = ?", [*changes.values(), referral_id])
    db.audit(actor, "referral_update", "referral", referral_id, changes)


# --------------------------------------------------------------- CLI
def _print_summary(m: dict) -> None:
    print(f"rows in:            {m['rows']}  {m['rows_by_program']}")
    print(f"people out:         {m['people']}  ({m['multi_program_people']} in 2+ programs)")
    print(f"pairs scored:       {m['pairs_scored']}  auto-link >= {m['auto_link']}, review >= {m['review_floor']}")
    print(f"review queue:       {m['review_pending']} pending, {m['review_decided']} decided")
    print(f"open referrals:     {m['referrals_open']}  {m['referrals_by_rule']}")
    a = m.get("accuracy")
    if a:
        print(f"accuracy vs key:    precision {a['precision']:.3f}  recall {a['recall']:.3f}  F1 {a['f1']:.3f}"
              f"  ({a['predicted_people']} IDs for {a['true_people']} real people; "
              f"{a['over_merged_ids']} over-merged, {a['split_people']} split)")
    else:
        print("accuracy vs key:    n/a (answer key does not match these sheets)")
    print(f"model:              {'trained now' if m['model'].get('trained') else 'loaded'} "
          f"({m['model'].get('model_path')}), {m['seconds']}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--retrain", action="store_true", help="re-estimate the Splink model")
    ap.add_argument("--auto-link", type=float)
    ap.add_argument("--review-floor", type=float)
    ap.add_argument("--demo-activity", action="store_true",
                    help="also add synthetic app activity: programmes, enrolments, referral follow-ups")
    a = ap.parse_args()
    _print_summary(run_pipeline(retrain=a.retrain, auto_link=a.auto_link, review_floor=a.review_floor))
    if a.demo_activity:
        from pathways.demo import seed_demo_activity
        print("demo activity:     ", seed_demo_activity())


if __name__ == "__main__":
    main()
