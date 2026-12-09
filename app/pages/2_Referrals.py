"""Referral queue: people flagged as ready for the next stage, routed to the owning team."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import hashlib  # noqa: E402

from common import actor, age_from, district_names, do, q, require, require_registry, setup, txt  # noqa: E402
from pathways.pipeline import update_referral  # noqa: E402
from pathways.rules import REFERRAL_STATUSES  # noqa: E402

setup("Referrals", ":material/assignment_ind:")
require("referrals")
require_registry()

HEADLINES = {
    "school_to_skilling": "school leavers eligible for skilling",
    "dropout_reengagement": "school dropouts to re-engage with a bridge course",
    "skilling_to_hiring": "skilling graduates not yet placed",
    "placement_retention": "placements with an overdue follow-up call",
    "alumni_mentor": "retained alumni to invite as mentors",
}

st.title("Referral queue")
st.caption("A referral is an offer to reach out, never an automatic decision about someone's access to support.")

refs = q("""SELECT r.*, u.name AS rule_name, p.display_name, p.birth_year, p.district_id, p.phone
            FROM referral r LEFT JOIN rule u USING (rule_id) LEFT JOIN person p USING (nirmaan_id)""")
# History rows can point at a person whose rows were since merged or unlinked.
refs["in_registry"] = refs["display_name"].notna()
refs["display_name"] = refs["display_name"].fillna("(no longer in registry)")
refs["rule_name"] = refs["rule_name"].fillna(refs["rule_id"])
for col in ("assigned_to", "notes", "status"):
    refs[col] = refs[col].map(lambda v: txt(v, ""))
refs.loc[refs["status"] == "", "status"] = "New"
active = refs[refs["active"].fillna(False).astype(bool)]
new = active[active["status"] == "New"]
rule_ids = list(dict.fromkeys(list(HEADLINES) + sorted(refs["rule_id"].unique())))
rule_names = dict(zip(refs["rule_id"], refs["rule_name"]))


def headline(rule_id: str) -> str:
    return HEADLINES.get(rule_id) or f"people flagged by '{rule_names.get(rule_id, rule_id)}'"


cols = st.columns(len(rule_ids))
for col, rule_id in zip(cols, rule_ids):
    n = int((new["rule_id"] == rule_id).sum())
    text = headline(rule_id)
    col.metric(text[0].upper() + text[1:], n, help="Flagged and not yet contacted")

# ---- filters (one row, scoping everything below)
f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
rules = f1.multiselect("Rule", rule_ids, format_func=lambda r: rule_names.get(r, r))
teams = f2.multiselect("Owner team", sorted(refs["owner_team"].dropna().unique()))
statuses = f3.multiselect("Status", REFERRAL_STATUSES, default=["New", "Contacted", "Not reachable"])
show_closed = f4.toggle("History", help="Include referrals that no longer apply")

view = refs if show_closed else active
if rules:
    view = view[view["rule_id"].isin(rules)]
if teams:
    view = view[view["owner_team"].isin(teams)]
if statuses:
    view = view[view["status"].isin(statuses)]
view = view.sort_values(["due_date", "rule_id"]).reset_index(drop=True)

if rules and len(rules) == 1:
    n = int((view["status"] == "New").sum())
    st.markdown(f"#### {n} {headline(rules[0])}, not yet contacted")

DIST = district_names()
table = pd.DataFrame({
    "referral_id": view["referral_id"],
    "Person": view["display_name"],
    "Age": [age_from(b) for b in view["birth_year"]],
    "District": view["district_id"].map(DIST).fillna("-"),
    "Phone": view["phone"].map(lambda v: txt(v, "-")),
    "Rule": view["rule_name"],
    "Why": view["reason"],
    "Owner team": view["owner_team"],
    "Due": pd.to_datetime(view["due_date"]).dt.date,
    "Status": view["status"],
    "Assigned to": view["assigned_to"],
    "Notes": view["notes"],
})
if flash := st.session_state.pop("ref_flash", None):
    st.toast(flash)
st.caption(f"{len(table)} referral(s). Edit status, assignee or notes in the table, then save.")
# Keyed by the rows shown: unsaved edits are stored by row position, so a different
# filter result must get a fresh editor rather than inherit edits meant for other people.
editor_key = "ref_editor_" + hashlib.sha1("|".join(table["referral_id"]).encode()).hexdigest()[:10]
edited = st.data_editor(
    table, hide_index=True, width="stretch", key=editor_key,
    disabled=["referral_id", "Person", "Age", "District", "Phone", "Rule", "Why", "Owner team", "Due"],
    column_config={
        "referral_id": None,
        "Why": st.column_config.TextColumn(width="large"),
        "Status": st.column_config.SelectboxColumn(options=REFERRAL_STATUSES, required=True),
        "Assigned to": st.column_config.TextColumn(help="Staff member who will make contact"),
    })

c1, c2 = st.columns([1, 4])
if c1.button("Save changes", type="primary", icon=":material/save:"):
    changes = []
    for before, after in zip(table.to_dict("records"), edited.to_dict("records")):
        # a cleared cell comes back as None; treat it the same as ""
        b = tuple(txt(before[k], "") for k in ("Status", "Assigned to", "Notes"))
        a = tuple(txt(after[k], "") for k in ("Status", "Assigned to", "Notes"))
        if a != b:
            changes.append((after["referral_id"], a))

    def save_all(changes, who):
        for rid, (status, assigned, notes) in changes:
            update_referral(rid, who, status=status or "New", assigned_to=assigned, notes=notes)

    st.session_state["ref_flash"] = f"Saved {len(changes)} referral(s)"
    do("Saving...", save_all, changes, actor())

openable = view[view["in_registry"]]
if len(openable):
    names = dict(zip(openable["nirmaan_id"], openable["display_name"]))
    pick = c2.selectbox("Open a profile", list(names), format_func=lambda nid: f"{names[nid]} · {nid}",
                        index=None, placeholder="Choose a person to see their full journey")
    if pick:
        st.session_state["profile_nid"] = pick
        st.session_state["profile_query"] = names[pick]
        st.session_state.pop("profile_search", None)
        st.switch_page("pages/1_Profile.py")

# ---- conversion
st.divider()
st.subheader("Did flags lead to action?")
conv = (refs.groupby(["rule_name", "status"]).size().unstack(fill_value=0)
        .reindex(columns=REFERRAL_STATUSES, fill_value=0))
conv["Flagged"] = conv.sum(axis=1)
conv["Enrolled %"] = (conv["Enrolled"] / conv["Flagged"].where(conv["Flagged"] > 0)).map(
    lambda v: "-" if pd.isna(v) else f"{v:.0%}")
st.dataframe(conv.reset_index().rename(columns={"rule_name": "Rule"}), hide_index=True, width="stretch")
