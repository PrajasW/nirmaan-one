"""Beneficiary registration in Nirmaan One.

A person registered in the app becomes one more source row (program "registration"),
so the same matching, journeys and rules apply to them as to any sheet row. Before
saving, staff see who the person might already be ("have we met before?"):

- link to an existing person -> a reviewer "same" decision, method "enrolment"
- confirm a new person       -> "different" decisions against the candidates shown,
                               so a later re-run does not merge them back silently
"""
from __future__ import annotations

import datetime as dt
import uuid

import pandas as pd

from pathways import db
from pathways.ingest import SheetLoad, to_source_records

REG_PROGRAM = "registration"
REG_SHEET = "Nirmaan One registrations"
FORM_FIELDS = ["full_name", "gender", "dob", "age", "phone", "guardian_name", "village", "district",
               "pincode", "aadhaar_last4", "consent"]


class RegistrationError(ValueError):
    pass


def _clean(form: dict) -> dict:
    out = {}
    for f in FORM_FIELDS:
        v = form.get(f)
        if isinstance(v, (dt.date, dt.datetime)):
            v = v.strftime("%d/%m/%Y")
        v = None if v is None else str(v).strip()
        out[f] = v or None
    if not out["full_name"]:
        raise RegistrationError("A name is needed to register someone.")
    if not out["district"]:
        raise RegistrationError("Choose a district.")
    if out["aadhaar_last4"] and (not out["aadhaar_last4"].isdigit() or len(out["aadhaar_last4"]) != 4):
        raise RegistrationError("Aadhaar: enter only the last 4 digits (the full number is never stored).")
    return out


def to_records(regs: pd.DataFrame) -> pd.DataFrame:
    """Registration rows -> standardised source_record rows (ID: REG-<reg_id>)."""
    if regs is None or regs.empty:
        return pd.DataFrame()
    raw = regs[FORM_FIELDS].astype(object).where(regs[FORM_FIELDS].notna(), None)
    # the registration date anchors an age to a birth year
    raw = raw.assign(start_date=pd.to_datetime(regs["registered_at"]).dt.strftime("%d/%m/%Y").values)
    mapping = {c: c for c in raw.columns}
    rec = to_source_records(SheetLoad(REG_PROGRAM, REG_SHEET, raw.reset_index(drop=True), mapping),
                            imported_at=dt.datetime.now().replace(microsecond=0))
    rec["source_record_id"] = "REG-" + regs["reg_id"].values
    rec["row_ref"] = regs["reg_id"].values
    return rec


def registration_records() -> pd.DataFrame:
    db.init_schema()
    return to_records(db.query("SELECT * FROM registration ORDER BY registered_at, reg_id"))


def preview_record(form: dict) -> pd.DataFrame:
    f = _clean(form)
    regs = pd.DataFrame([{**f, "reg_id": "PREVIEW", "registered_at": dt.datetime.now()}])
    return to_records(regs)


def find_candidates(form: dict, limit: int = 5, floor: float = 0.05) -> pd.DataFrame:
    """Existing people this registration may already be, best first.

    Scores the new row against every linkable source row with the saved Splink model,
    then keeps the best score per person. Returns nirmaan_id, display_name,
    district_id, phone, programs, match_probability, source_record_id (best row).
    """
    from pathways.matching import load_linker, match_input
    from pathways.config import settings

    cols = ["nirmaan_id", "display_name", "district_id", "phone", "programs", "match_probability",
            "source_record_id"]
    if not db.table_exists("link") or not settings().model_path.exists():
        return pd.DataFrame(columns=cols)
    new = preview_record(form)
    if new.empty or new["consent_std"].iloc[0] == "no":
        return pd.DataFrame(columns=cols)
    records = db.query("SELECT * FROM source_record")
    existing = match_input(records)
    if existing.empty:
        return pd.DataFrame(columns=cols)
    left = match_input(new)
    linker = load_linker(existing)
    tm = linker.table_management
    scored = linker.inference.score_pairs(
        tm.register_table(left, "__new_registration", overwrite=True),
        tm.register_table(existing, "__existing_records", overwrite=True)).as_pandas_dataframe()
    scored = scored[scored["match_probability"] >= floor]
    if scored.empty:
        return pd.DataFrame(columns=cols)
    link = db.query("SELECT source_record_id, nirmaan_id FROM link")
    scored = scored.merge(link, left_on="source_record_id_r", right_on="source_record_id")
    best = (scored.sort_values("match_probability", ascending=False)
            .drop_duplicates("nirmaan_id").head(limit))
    people = db.query("SELECT nirmaan_id, display_name, district_id, phone, programs FROM person")
    out = best[["nirmaan_id", "match_probability", "source_record_id"]].merge(people, on="nirmaan_id")
    return out[cols].reset_index(drop=True)


def register(form: dict, actor: str, link_to: str | None = None,
             dismissed: pd.DataFrame | None = None, rebuild_after: bool = True) -> str | None:
    """Save a registration and rebuild the registry. Returns the person's Nirmaan ID.

    link_to: a Nirmaan ID the staff member confirmed this is.
    dismissed: candidates shown and rejected (columns source_record_id, match_probability).
    """
    from pathways.pipeline import rebuild

    f = _clean(form)
    db.init_schema()
    if not db.table_exists("link"):
        raise RegistrationError("Build the registry first (Data sources → Run Pathways).")
    now = dt.datetime.now().replace(microsecond=0)
    reg_id = "R" + uuid.uuid4().hex[:7].upper()
    row = pd.DataFrame([{**f, "reg_id": reg_id, "notes": form.get("notes") or None, "linked_to": link_to,
                         "registered_by": actor, "registered_at": now}])
    rec = to_records(row)
    rid = rec["source_record_id"].iloc[0]

    anchor = None
    if link_to and rec["consent_std"].iloc[0] == "no":
        raise RegistrationError("This person declined cross-program data sharing, so their records cannot be "
                                "linked. Register them as a new, unlinked person instead.")
    if link_to:
        anchors = db.query("SELECT source_record_id FROM link WHERE nirmaan_id = ? ORDER BY source_record_id",
                           [link_to])
        if anchors.empty:
            raise RegistrationError(f"{link_to} is no longer in the registry; search again.")
        anchor = anchors["source_record_id"].iloc[0]

    with db.connect() as con:
        con.execute("BEGIN")
        try:
            cols = [r[0] for r in con.execute("DESCRIBE registration").fetchall()]
            con.register("_r", row[cols])
            con.execute("INSERT INTO registration SELECT * FROM _r")
            con.unregister("_r")
            src_cols = [r[0] for r in con.execute("DESCRIBE source_record").fetchall()]
            con.register("_s", rec.reindex(columns=src_cols))
            con.execute("INSERT INTO source_record SELECT * FROM _s")
            con.unregister("_s")
            decisions = []
            if anchor:
                decisions.append((anchor, 1.0, "same"))
            for d in (dismissed.itertuples() if dismissed is not None else []):
                decisions.append((d.source_record_id, float(d.match_probability), "different"))
            for other, p, decision in decisions:
                key, l, r = db.pair_key(rid, other)
                con.execute("DELETE FROM match_review WHERE pair_key = ?", [key])
                con.execute("INSERT INTO match_review VALUES (?, ?, ?, ?, ?, 'enrolment', ?, ?, ?)",
                            [key, l, r, p, decision, actor, now, now])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    db.audit(actor, "register", "registration", reg_id,
             {"source_record_id": rid, "linked_to": link_to,
              "dismissed": [] if dismissed is None else dismissed["source_record_id"].tolist()})
    if not rebuild_after:
        return link_to
    rebuild(actor=actor)
    nid = db.query("SELECT nirmaan_id FROM link WHERE source_record_id = ?", [rid])
    return nid["nirmaan_id"].iloc[0]
