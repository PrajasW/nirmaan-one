"""Programmes: create programmes, enrol beneficiaries, update their progress."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import datetime as dt  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import (ACCENT, PROGRAM_COLORS, actor, can, district_names, goto, page_header, q, refresh,  # noqa: E402
                    require, require_registry, setup, txt)
from pathways.config import settings  # noqa: E402
from pathways.programmes import (EDITABLE, PROGRAM_TYPES, STATUS_FOR, STATUSES, ProgrammeError,  # noqa: E402
                                 create_programme, enrol, sheet_programmes, update_enrollments)
from pathways.reports import program_performance  # noqa: E402

setup("Programmes", ":material/school:")
page_header("Programme Management", "Create programmes, enrol beneficiaries and update their progress.")
require("programmes")
require_registry()
DIST = district_names()
as_of = settings().as_of
ABOUT = {"school_adoption": "Education and school support in adopted government schools",
         "skilling": "Vocational and digital skills courses at Nirmaan skill centres",
         "impact_hiring": "Placement with employer partners, with 3- and 6-month retention follow-ups"}
SHORT = {"school_adoption": "School", "skilling": "Skilling", "impact_hiring": "Hiring"}

events = q("SELECT nirmaan_id, program, event_type, event_date, details FROM journey_event")
people = q("SELECT nirmaan_id, display_name, district_id FROM person")
progs = q("SELECT * FROM programme ORDER BY created_at DESC")
enr = q("SELECT * FROM enrollment")
perf = program_performance(events).set_index("program")
catalogue = sheet_programmes(events)

ui.metric_cards([
    {"label": "Programme areas", "value": "3", "note": "School · Skilling · Hiring", "accent": ACCENT["navy"]},
    {"label": "Schools, batches & employers", "value": f"{len(catalogue):,}", "accent": ACCENT["slate"],
     "note": "On record in the programme sheets"},
    {"label": "Run in Nirmaan One", "value": f"{len(progs):,}", "accent": ACCENT["teal"],
     "note": f"{int((progs['status'] == 'Active').sum()) if len(progs) else 0} active"},
    {"label": "Enrolled through the app", "value": f"{len(enr):,}", "accent": ACCENT["mint"],
     "note": f"{int(enr['status'].isin(['Completed', 'Placed']).sum()) if len(enr) else 0} completed or placed"},
])

# ---------------------------------------------------------------- program area cards
cols = st.columns(3, gap="medium")
for col, program in zip(cols, ["school_adoption", "skilling", "impact_hiring"]):
    r = perf.loc[program]
    rate = r["Completion rate"]
    done_label = "Retained 6 months" if program == "impact_hiring" else "Completed"
    with ui.panel(col, f"area_{program}"):
        ui.html_block(
            f'<div class="n1-kicker" style="color:{PROGRAM_COLORS[program]}">▤ PROGRAMME AREA</div>'
            f'<div class="n1-h3" style="font-size:17px;margin-top:8px">{PROGRAM_TYPES[program]}</div>'
            f'<div class="n1-small">{ui.esc(ABOUT[program])}</div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:14px">'
            f'<div><span class="n1-small">{"Placed" if program == "impact_hiring" else "Enrolled"}</span>'
            f'<div style="font-size:24px;font-weight:750">{int(r["People"]):,}</div></div>'
            f'<div><span class="n1-small">{done_label}</span>'
            f'<div style="font-size:24px;font-weight:750">{int(r["Completed"]):,}</div></div></div>'
            + ui.bars([("", int(round(100 * (rate or 0))), "", PROGRAM_COLORS[program])], 100)
            + f'<div class="n1-small" style="color:#1c2638;font-weight:600">{(rate or 0):.0%} completed, of the '
              f'{int(r["Completed"] + r["Dropped out"]):,} who '
              f'{"left the job or reached 6 months" if program == "impact_hiring" else "finished or dropped out"}'
              f'</div>')
        if st.button("View beneficiaries", key=f"area_btn_{program}", width="stretch"):
            goto("beneficiaries", ben_p=SHORT[program])


# ---------------------------------------------------------------- create programme
@st.dialog("Create programme", width="large")
def create_dialog():
    st.caption("A programme is one run of an intervention: a school adopted this year, a skilling batch, a hiring drive.")
    c = st.columns(2)
    name = c[0].text_input("Programme name *", placeholder="e.g. Customer Care batch Jan 2027 – Kukatpally")
    area = c[1].selectbox("Programme area *", list(PROGRAM_TYPES), format_func=PROGRAM_TYPES.get)
    c = st.columns(3)
    district = c[0].selectbox("District", [""] + list(DIST), format_func=lambda d: DIST.get(d, "Any district"))
    centre = c[1].text_input("Centre / school / employer")
    capacity = c[2].number_input("Capacity", 0, 5000, 30, help="0 = no limit")
    c = st.columns(2)
    start = c[0].date_input("Start date", value=as_of, format="DD/MM/YYYY")
    end = c[1].date_input("End date", value=None, format="DD/MM/YYYY")
    desc = st.text_area("Description", height=80)
    if st.button("Create programme", type="primary", icon=":material/add:"):
        try:
            pid = create_programme(name, area, actor(), district_id=district or None, centre=centre,
                                   start_date=start, end_date=end, capacity=int(capacity) or None,
                                   description=desc)
        except ProgrammeError as e:
            st.error(str(e))
            return
        refresh()
        st.session_state["prog_sel"] = pid
        st.session_state["prog_flash"] = f"Created {name} ({pid})"
        st.rerun()


managed, recorded = st.tabs([f"Managed in Nirmaan One ({len(progs)})", f"Recorded in programme sheets ({len(catalogue)})"])

with managed:
    c = st.columns([4, 1.4])
    c[0].caption("Programmes created here. Enrol people and record progress: every update joins their journey "
                 "and re-checks eligibility for the next stage.")
    if can("programmes") and c[1].button("Create programme", type="primary", icon=":material/add:",
                                         width="stretch"):
        create_dialog()
    if flash := st.session_state.pop("prog_flash", None):
        st.toast(flash, icon=":material/check_circle:")
    if progs.empty:
        with ui.panel(st, "no_progs"):
            st.markdown("**No programmes yet.** Create the first one to start enrolling beneficiaries, "
                        "or enrol people straight from **Eligibility & Transitions**.")
    else:
        counts = enr.groupby("programme_id")["enrollment_id"].count() if len(enr) else pd.Series(dtype=int)
        done = enr[enr["status"].isin(["Completed", "Placed"])].groupby("programme_id")["enrollment_id"].count() \
            if len(enr) else pd.Series(dtype=int)
        table = pd.DataFrame({
            "Programme": progs["name"], "Area": progs["program"].map(PROGRAM_TYPES),
            "District": progs["district_id"].map(DIST).fillna("Any"),
            "Starts": pd.to_datetime(progs["start_date"]).dt.date,
            "Enrolled": progs["programme_id"].map(counts).fillna(0).astype(int),
            "Capacity": progs["capacity"],
            "Completed": progs["programme_id"].map(done).fillna(0).astype(int), "ID": progs["programme_id"]})
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Programme": st.column_config.TextColumn(width="large"),
            "Starts": st.column_config.DateColumn(format="DD MMM YYYY", width="small"),
            "Enrolled": st.column_config.NumberColumn(width="small"),
            "Capacity": st.column_config.NumberColumn(format="%d", width="small"),
            "Completed": st.column_config.NumberColumn(width="small"),
            "ID": st.column_config.TextColumn(width="small")})

        ids = progs["programme_id"].tolist()
        if st.session_state.get("prog_sel") not in ids:
            st.session_state["prog_sel"] = ids[0]
        pid = st.selectbox("Open programme", ids, key="prog_sel",
                           format_func=lambda i: f"{progs.set_index('programme_id').loc[i, 'name']} · {i}")
        pr = progs.set_index("programme_id").loc[pid]
        mine = enr[enr["programme_id"] == pid].merge(people, on="nirmaan_id", how="left")

        with ui.panel(st, "prog_detail"):
            ui.html_block(f'<div class="n1-kicker">{ui.esc(PROGRAM_TYPES[pr["program"]].upper())}</div>'
                          f'<div class="n1-h3" style="font-size:18px;margin:6px 0 2px">{ui.esc(pr["name"])}</div>'
                          f'<div class="n1-small">{ui.esc(txt(pr["description"], "No description"))} · '
                          f'{ui.esc(DIST.get(pr["district_id"], "Any district"))} · '
                          f'{ui.esc(txt(pr["centre"], "no centre set"))}</div>')
            cap = pr["capacity"]
            n = len(mine)
            if pd.notna(cap):
                ui.html_block(ui.bars([("Seats filled", n, f"{n} of {int(cap)}", PROGRAM_COLORS[pr["program"]])],
                                      int(cap)))

            # enrol
            taken = set(mine["nirmaan_id"])
            pool = people[~people["nirmaan_id"].isin(taken)]
            if pd.notna(pr["district_id"]) and pr["district_id"]:
                local_first = st.toggle(f"Only people from {DIST.get(pr['district_id'], pr['district_id'])}",
                                        value=True, key=f"local_{pid}")
                if local_first:
                    pool = pool[pool["district_id"] == pr["district_id"]]
            label = dict(zip(pool["nirmaan_id"], pool["display_name"].fillna("(no name)") + " · " +
                             pool["nirmaan_id"] + " · " + pool["district_id"].map(DIST).fillna("-")))
            c = st.columns([4, 1.3, 1.3])
            pick = c[0].multiselect("Enrol beneficiaries", list(label), format_func=label.get,
                                    key=f"enrol_pick_{pid}", placeholder="Search by name or Nirmaan ID")
            when = c[1].date_input("Enrolled on", value=as_of, key=f"enrol_on_{pid}", format="DD/MM/YYYY")
            c[2].markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if c[2].button("Enrol", type="primary", icon=":material/person_add:", disabled=not pick,
                           key=f"enrol_btn_{pid}", width="stretch"):
                try:
                    with st.spinner("Enrolling and updating journeys..."):
                        new = enrol(pid, pick, actor(), enrolled_on=when)
                except ProgrammeError as e:
                    st.error(str(e))
                else:
                    refresh()
                    st.session_state["prog_flash"] = f"Enrolled {len(new)} beneficiaries"
                    st.session_state.pop(f"enrol_pick_{pid}", None)
                    st.rerun()

            # progress
            if mine.empty:
                st.caption("Nobody is enrolled yet.")
            else:
                ui.h3("Progress", "Edit the table, then save. Completing a skilling course with the assessment "
                      "passed flags the person for Impact Hiring after 30 days unplaced.")
                ed = mine[["enrollment_id", "display_name", "nirmaan_id", "enrolled_on"] + EDITABLE].copy()
                ed["enrolled_on"] = pd.to_datetime(ed["enrolled_on"]).dt.date
                ed["completed_on"] = pd.to_datetime(ed["completed_on"]).dt.date
                for col in ("assessment", "employer", "job_role", "notes"):
                    ed[col] = ed[col].astype(object).where(ed[col].notna(), "")
                is_job = pr["program"] == "impact_hiring"
                cfg = {
                    "enrollment_id": None, "display_name": st.column_config.TextColumn("Name", disabled=True),
                    "nirmaan_id": st.column_config.TextColumn("ID", disabled=True, width="medium"),
                    "enrolled_on": st.column_config.DateColumn("Enrolled", disabled=True, format="DD MMM YYYY"),
                    "status": st.column_config.SelectboxColumn("Status", options=STATUS_FOR[pr["program"]],
                                                               required=True),
                    "progress": st.column_config.NumberColumn("Progress %", min_value=0, max_value=100, step=5),
                    "assessment": st.column_config.SelectboxColumn("Assessment", options=["", "pass", "fail"]),
                    "completed_on": st.column_config.DateColumn("Completed / joined", format="DD MMM YYYY"),
                    "employer": st.column_config.TextColumn("Employer") if is_job else None,
                    "job_role": st.column_config.TextColumn("Job role") if is_job else None,
                    "salary": st.column_config.NumberColumn("Salary / month", min_value=0) if is_job else None,
                    "notes": st.column_config.TextColumn("Notes"),
                }
                if pr["program"] != "skilling":
                    cfg["assessment"] = None
                key = f"prog_editor_{pid}_{abs(hash(tuple(ed['enrollment_id'])))}"
                edited = st.data_editor(ed, hide_index=True, width="stretch", key=key, column_config=cfg)
                if st.button("Save progress", type="primary", icon=":material/save:", key=f"save_{pid}"):
                    orig = ed.set_index("enrollment_id")
                    new = edited.set_index("enrollment_id")
                    changed = [i for i in new.index
                               if any(txt(new.at[i, c], "") != txt(orig.at[i, c], "") for c in EDITABLE)]
                    try:
                        with st.spinner("Saving and re-checking eligibility..."):
                            n = update_enrollments(new.loc[changed, EDITABLE].reset_index(), actor())
                    except (ProgrammeError, ValueError) as e:
                        st.error(f"Could not save: {e}")
                    else:
                        refresh()
                        st.session_state["prog_flash"] = f"Saved {n} update(s)" if n else "Nothing changed"
                        st.rerun()

with recorded:
    st.caption("Programmes as the programme sheets record them: each adopted school, each skilling course at each "
               "centre, and each employer partner. Counts are unique people.")
    area = st.segmented_control("Area", list(PROGRAM_TYPES), format_func=PROGRAM_TYPES.get,
                                default="skilling", key="cat_area")
    cat = catalogue[catalogue["program"] == (area or "skilling")].copy()
    if (area or "skilling") == "impact_hiring":
        cat = cat.rename(columns={"name": "Employer", "placed": "Placed"})[["Employer", "Placed"]]
        st.dataframe(cat.sort_values("Placed", ascending=False), hide_index=True, width="stretch")
    else:
        exited = cat["completed"] + cat["dropped"]
        cat["Completion rate"] = (cat["completed"] / exited.where(exited > 0)).fillna(0) * 100
        cat = cat.rename(columns={"name": "Programme", "enrolled": "Enrolled", "completed": "Completed",
                                  "dropped": "Dropped out"})
        st.dataframe(cat[["Programme", "Enrolled", "Completed", "Dropped out", "Completion rate"]],
                     hide_index=True, width="stretch", column_config={
                         "Completion rate": st.column_config.ProgressColumn(
                             "Completion rate", min_value=0, max_value=100, format="%.0f%%")})
