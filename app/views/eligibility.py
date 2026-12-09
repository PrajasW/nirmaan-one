"""Eligibility & transitions: people flagged as ready for the next stage, routed to the owning team,
and moved forward by enrolling them in the next programme."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import hashlib  # noqa: E402

import ui  # noqa: E402
from charts import referral_outcomes  # noqa: E402
from common import (ACCENT, actor, age_from, chart, district_names, do, goto, page_header, q, refresh,  # noqa: E402
                    require, require_registry, setup, txt)
from pathways.config import settings  # noqa: E402
from pathways.pipeline import rebuild, update_referral  # noqa: E402
from pathways.programmes import PROGRAM_TYPES, ProgrammeError, enrol  # noqa: E402
from pathways.rules import REFERRAL_STATUSES  # noqa: E402

setup("Eligibility & Transitions", ":material/fact_check:")
page_header("Eligibility & Transitions", "Identify beneficiaries who may qualify for the next stage, and move them "
            "forward.")
require("referrals")
require_registry()

HEADLINES = {
    "school_to_skilling": "school leavers eligible for skilling",
    "dropout_reengagement": "school dropouts to re-engage with a bridge course",
    "skilling_to_hiring": "skilling graduates not yet placed",
    "placement_retention": "placements with an overdue follow-up call",
    "alumni_mentor": "retained alumni to invite as mentors",
}

refs = q("""SELECT r.*, u.name AS rule_name, u.target_program, p.display_name, p.birth_year, p.district_id, p.phone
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


ACCENTS = [ACCENT["navy"], ACCENT["slate"], ACCENT["teal"], ACCENT["mint"], ACCENT["action"]]
ui.metric_cards([{"label": rule_names.get(r, r), "value": f"{int((new['rule_id'] == r).sum()):,}",
                  "note": headline(r), "accent": ACCENTS[i % len(ACCENTS)],
                  "help": "Flagged and not yet contacted"} for i, r in enumerate(rule_ids)])
st.caption("A referral is an offer to reach out, never an automatic decision about someone's access to support.")

queue = ui.panel(st, "queue")
# ---- filters (one row, scoping everything below)
f1, f2, f3, f4 = queue.columns([1.6, 1.6, 2.7, 1.1])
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

with queue:
    if rules and len(rules) == 1:
        n = int((view["status"] == "New").sum())
        ui.h3(f"{n} {headline(rules[0])}, not yet contacted")
    else:
        ui.h3("Transition recommendations", "Verify eligibility with the person before enrolling them")

DIST = district_names()
# the columns staff edit come first, so they are on screen without scrolling sideways
table = pd.DataFrame({
    "referral_id": view["referral_id"],
    "Person": view["display_name"],
    "Rule": view["rule_name"],
    "Status": view["status"],
    "Due": pd.to_datetime(view["due_date"]).dt.date,
    "Assigned to": view["assigned_to"],
    "Notes": view["notes"],
    "Why": view["reason"],
    "District": view["district_id"].map(DIST).fillna("-"),
    "Age": [age_from(b) for b in view["birth_year"]],
    "Phone": view["phone"].map(lambda v: txt(v, "-")),
    "Owner team": view["owner_team"],
})
if teams:
    table = table.drop(columns=["Owner team"])
if flash := st.session_state.pop("ref_flash", None):
    st.toast(flash)
queue.caption(f"{len(table)} referral(s). Edit status, assignee or notes in the table, then save.")
# Keyed by the rows shown: unsaved edits are stored by row position, so a different
# filter result must get a fresh editor rather than inherit edits meant for other people.
editor_key = "ref_editor_" + hashlib.sha1("|".join(table["referral_id"]).encode()).hexdigest()[:10]
edited = queue.data_editor(
    table, hide_index=True, width="stretch", key=editor_key,
    disabled=["referral_id", "Person", "Age", "District", "Phone", "Rule", "Why", "Owner team", "Due"],
    column_config={
        "referral_id": None,
        "Person": st.column_config.TextColumn(pinned=True, width="medium"),
        "Due": st.column_config.DateColumn(format="DD MMM YYYY"),
        "Why": st.column_config.TextColumn(width="large"),
        "Status": st.column_config.SelectboxColumn(options=REFERRAL_STATUSES, required=True),
        "Assigned to": st.column_config.TextColumn(help="Staff member who will make contact"),
    })

c1, c2 = queue.columns([1, 4])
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
        st.session_state.pop("profile_search", None)
        goto("profile", profile_nid=pick, profile_query="")

# ---- move someone forward: enrol in the next programme
NEXT = {"school_to_skilling": "skilling", "dropout_reengagement": "skilling", "skilling_to_hiring": "impact_hiring"}
progs = q("SELECT * FROM programme WHERE status = 'Active' ORDER BY name")
movable = active[active["in_registry"] & active["rule_id"].isin(NEXT) & (active["status"] != "Enrolled")]
with ui.panel(st, "enrol_next"):
    ui.h3("Enrol in the next programme", "Closes the loop: creates the enrolment, marks the referral Enrolled, "
          "and adds it to the person's journey")
    if movable.empty:
        st.caption("No open referral is waiting for an enrolment.")
    else:
        label = dict(zip(movable["referral_id"], movable["display_name"] + " · " + movable["rule_name"] + " · " +
                         movable["nirmaan_id"]))
        c = st.columns([3, 3, 1.4, 1.2])
        rid = c[0].selectbox("Referral", list(label), format_func=label.get, key="next_ref")
        target = NEXT[movable.set_index("referral_id").loc[rid, "rule_id"]]
        options = progs[progs["program"] == target]
        if options.empty:
            c[1].info(f"No active {PROGRAM_TYPES[target]} programme yet: create one under **Programmes**.")
        else:
            names_p = dict(zip(options["programme_id"], options["name"]))
            pid = c[1].selectbox(f"{PROGRAM_TYPES[target]} programme", list(names_p), format_func=names_p.get,
                                 key="next_prog")
            when = c[2].date_input("Enrolled on", value=settings().as_of, key="next_on", format="DD/MM/YYYY")
            c[3].markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if c[3].button("Enrol", type="primary", icon=":material/arrow_forward:", width="stretch"):
                nid = movable.set_index("referral_id").loc[rid, "nirmaan_id"]
                try:
                    with st.spinner("Enrolling and updating the journey..."):
                        enrol(pid, [nid], actor(), enrolled_on=when, referral_id=rid, rebuild_after=False)
                        update_referral(rid, actor(), status="Enrolled",
                                        notes=f"Enrolled in {names_p[pid]} on {when:%d %b %Y}")
                        rebuild(actor=actor())
                except ProgrammeError as e:
                    st.error(str(e))
                else:
                    refresh()
                    st.session_state["ref_flash"] = f"Enrolled {label[rid].split(' · ')[0]} in {names_p[pid]}"
                    st.rerun()

# ---- conversion
with ui.panel(st, "conversion"):
    ui.h3("Did flags lead to action?", "Every referral by its current status, including closed ones")
    if refs.empty:
        st.caption("No referrals yet.")
    else:
        fig, out = referral_outcomes(refs, rule_names)
        chart(fig, out, key="ref_outcomes")
