"""Data quality report per program sheet, plus the audit trail."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import PROGRAM_LABELS, q, require, require_registry, setup  # noqa: E402

setup("Data quality", ":material/fact_check:")
require("quality")
require_registry()

st.title("Data quality")
st.caption("What each program sheet is missing or gets wrong. Share this with each program so the "
           "next sheet links better.")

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
cov = pd.DataFrame(rows)
st.subheader("Field completeness")
st.dataframe(cov, hide_index=True, width="stretch", column_config={
    name: st.column_config.ProgressColumn(name, min_value=0.0, max_value=1.0, format="percent")
    for name in checks})

st.subheader("Values that need fixing at source")
c1, c2 = st.columns(2)
bad_phone = recs[present("f_phone") & ~present("phone_std")]
bad_dob = recs[present("f_dob") & ~present("dob_std")]
unmapped_d = recs[present("f_district") & ~present("district_id")]
unmapped_s = recs[present("f_school") & ~present("school_id")]
with c1:
    st.metric("Phone numbers that are not valid 10-digit mobiles", len(bad_phone))
    if len(bad_phone):
        st.dataframe(bad_phone[["program", "row_ref", "f_phone"]].rename(columns={"f_phone": "Phone as entered"}),
                     hide_index=True, width="stretch")
    st.metric("Dates of birth that could not be read", len(bad_dob))
    if len(bad_dob):
        st.dataframe(bad_dob[["program", "row_ref", "f_dob"]], hide_index=True, width="stretch")
with c2:
    st.metric("District names not on the master list", len(unmapped_d))
    if len(unmapped_d):
        st.dataframe(unmapped_d.groupby("f_district").size().rename("Rows").reset_index(), hide_index=True)
    st.metric("School names not on the master list", len(unmapped_s))
    if len(unmapped_s):
        st.dataframe(unmapped_s.groupby("f_school").size().rename("Rows").reset_index(), hide_index=True)

st.subheader("Consent")
cons = recs.groupby(["program", "consent_std"]).size().unstack(fill_value=0)
cons.index = cons.index.map(lambda p: PROGRAM_LABELS.get(p, p))
st.dataframe(cons.rename(columns={"yes": "Consented", "no": "Declined (kept unlinked)", "unknown": "Not recorded"}),
             width="stretch")

st.subheader("Column mapping used")
for (program, sheet), g in recs.groupby(["program", "source_sheet"]):
    raw = json.loads(g["raw_json"].iloc[0])
    with st.expander(f"{PROGRAM_LABELS.get(program, program)} · {sheet} · {len(raw)} columns"):
        st.write(", ".join(f"`{c}`" for c in raw))

st.subheader("Audit trail")
st.caption("Who ran, linked, unlinked, reviewed or changed what.")
audit = q("SELECT ts, actor, action, entity, entity_id, details FROM audit_log ORDER BY ts DESC LIMIT 500")
st.dataframe(audit, hide_index=True, width="stretch")
