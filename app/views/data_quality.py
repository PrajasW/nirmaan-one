"""Data quality report per program sheet, plus the audit trail."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import PROGRAM_LABELS, page_header, q, require, require_registry, setup  # noqa: E402

setup("Data Quality", ":material/rule:")
page_header("Data Quality", "What each programme sheet is missing or gets wrong.")
require("quality")
require_registry()


recs = q("SELECT * FROM source_record")


def present(col):
    return recs[col].notna() & (recs[col].astype(str).str.strip() != "")


checks = {
    "Name": present("given_name"),
    "Surname (not just an initial)": present("surname"),
    "Gender": present("gender_std"),
    "Exact DOB": present("dob_std"),
    "DOB or age": present("birth_year"),
    "Valid phone": present("phone_std"),
    "Father / guardian": present("guardian_given"),
    "District recognised": present("district_id"),
    "Aadhaar last 4": present("aadhaar4"),
    "Consent recorded": recs["consent_std"] != "unknown",
}
rows = []
for program, idx in recs.groupby("program").groups.items():
    row = {"Program": PROGRAM_LABELS.get(program, program), "Rows": len(idx)}
    for name, mask in checks.items():
        row[name] = float(mask.loc[idx].mean())
    rows.append(row)
cov = pd.DataFrame(rows).rename(columns={"Program": "Programme"})
cov[list(checks)] = cov[list(checks)] * 100
with ui.panel(st, "completeness"):
    ui.h3("Field completeness", "Share of each sheet's rows with the field filled in and readable")
    st.dataframe(cov, hide_index=True, width="stretch", column_config={
        "Programme": st.column_config.TextColumn(width="medium"),
        **{name: st.column_config.NumberColumn(name, format="%.0f%%", width="small") for name in checks}})
    st.caption("Percent of rows with the field present and readable. Low numbers mean the sheet is missing "
               "information that helps link people.")

bad_phone = recs[present("f_phone") & ~present("phone_std")]
bad_dob = recs[present("f_dob") & ~present("dob_std")]
unmapped_d = recs[present("f_district") & ~present("district_id")]
unmapped_s = recs[present("f_school") & ~present("school_id")]
issues = [
    ("Phone numbers", bad_phone, "are valid 10-digit mobiles", "are not valid 10-digit mobiles",
     bad_phone[["program", "row_ref", "f_phone"]].rename(columns={"f_phone": "Phone as entered"})),
    ("Dates of birth", bad_dob, "could be read", "could not be read",
     bad_dob[["program", "row_ref", "f_dob"]].rename(columns={"f_dob": "DOB as entered"})),
    ("District names", unmapped_d, "are on the master list", "are not on the master list",
     unmapped_d.groupby("f_district").size().rename("Rows").reset_index()),
    ("School names", unmapped_s, "are on the master list", "are not on the master list",
     unmapped_s.groupby("f_school").size().rename("Rows").reset_index()),
]
with ui.panel(st, "fixes"):
    ui.h3("Values that need fixing at source", "Send these back to each programme so the next sheet links better")
    cols = st.columns(2)
    for i, (what, bad, ok_text, bad_text, detail) in enumerate(issues):
        with cols[i % 2]:
            if bad.empty:
                ui.html_block(ui.ok_tile(f"All {what.lower()} {ok_text}"))
            else:
                ui.html_block(ui.ok_tile(f"{len(bad):,} {what.lower()} {bad_text}", good=False))
                st.dataframe(detail.rename(columns={"program": "Programme", "row_ref": "Row"}), hide_index=True,
                             width="stretch")
            st.write("")

c1, c2 = st.columns(2, gap="medium")
with ui.panel(c1, "consent"):
    ui.h3("Consent for cross-programme sharing", "Declined rows are kept unlinked")
    cons = recs.groupby(["program", "consent_std"]).size().unstack(fill_value=0)
    cons.index = cons.index.map(lambda p: PROGRAM_LABELS.get(p, p))
    cons.index.name = "Programme"
    cons = cons.reindex(columns=["yes", "no", "unknown"], fill_value=0).fillna(0).astype(int)
    st.dataframe(cons.rename(columns={"yes": "Consented", "no": "Declined", "unknown": "Unknown"}).reset_index(),
                 hide_index=True, width="stretch", column_config={
                     "Programme": st.column_config.TextColumn(width="medium"),
                     **{c: st.column_config.NumberColumn(c, width="small") for c in ["Consented", "Declined", "Unknown"]}})
with ui.panel(c2, "columns"):
    ui.h3("Columns in each sheet", "Headers as they arrived; Data Sources maps them to standard fields")
    for (program, sheet), g in recs.groupby(["program", "source_sheet"]):
        raw = json.loads(g["raw_json"].iloc[0])
        with st.expander(f"{PROGRAM_LABELS.get(program, program)} · {sheet} · {len(raw)} columns"):
            st.write(", ".join(f"`{c}`" for c in raw))

ACTIONS = {"pipeline_run": "Ran Pathways", "rematch": "Re-scored matches", "review_same": "Confirmed same person",
           "review_different": "Marked different people", "review_undo": "Undid a decision", "unlink": "Unlinked a row",
           "referral_update": "Updated a referral", "register": "Registered a beneficiary",
           "create_programme": "Created a programme", "enrol": "Enrolled beneficiaries",
           "update_enrollment": "Updated progress", "edit_rules": "Edited rules"}


def summary(action, details):
    try:
        d = json.loads(details or "{}")
    except ValueError:
        return ""
    if action == "pipeline_run":
        return f"{len(d.get('sheets', []))} sheet(s)" + (", re-trained the model" if d.get("retrain") else "")
    if action == "referral_update":
        return ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in d.items() if k in ("status", "assigned_to", "notes"))
    if action == "enrol":
        return f"{len(d.get('enrollments', []))} enrolment(s)"
    if action == "register":
        return f"linked to {d['linked_to']}" if d.get("linked_to") else "new person"
    if action in ("create_programme",):
        return d.get("name", "")
    if action == "update_enrollment":
        return ", ".join(f"{k}: {v}" for k, v in d.items())
    return ""


with ui.panel(st, "audit"):
    ui.h3("Audit trail", "Who ran, linked, unlinked, reviewed or changed what (latest 500)")
    audit = q("SELECT ts, actor, action, entity, entity_id, details FROM audit_log ORDER BY ts DESC LIMIT 500")
    st.dataframe(pd.DataFrame({
        "When": pd.to_datetime(audit["ts"]), "Who": audit["actor"],
        "What": audit["action"].map(lambda a: ACTIONS.get(a, a.replace("_", " ").capitalize())),
        "Record": audit["entity_id"], "Details": [summary(a, d) for a, d in zip(audit["action"], audit["details"])]}),
        hide_index=True, width="stretch", column_config={
            "When": st.column_config.DatetimeColumn(format="DD MMM YYYY, HH:mm"),
            "Details": st.column_config.TextColumn(width="large")})
