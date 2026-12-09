"""Beneficiaries: the directory of everyone Nirmaan has met, and registration with a duplicate check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import datetime as dt  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import (ACCENT, actor, active_ids, age_from, can, district_names, goto, nav_link,  # noqa: E402
                    page_header, programme_path, q, refresh, require, require_registry, setup, txt)
from pathways.config import settings  # noqa: E402
from pathways.programmes import PROGRAM_TYPES, ProgrammeError, enrol  # noqa: E402
from pathways.registry import RegistrationError, find_candidates, register  # noqa: E402

setup("Beneficiaries", ":material/groups:")
head = st.columns([5, 1.3], vertical_alignment="center")
with head[0]:
    page_header("Beneficiaries", "Register beneficiaries and manage individual records across programmes.")
if can("register") and head[1].button("Register beneficiary", type="primary", icon=":material/person_add:",
                                      width="stretch"):
    st.session_state["_open_register"] = True
require("profile")
require_registry()
DIST = district_names()
as_of = pd.Timestamp(settings().as_of)

people = q("SELECT * FROM person")
last = q("SELECT nirmaan_id, program, event_type, event_date FROM journey_event "
         "QUALIFY row_number() OVER (PARTITION BY nirmaan_id ORDER BY event_date DESC, event_id DESC) = 1")
alumni = set(q("SELECT DISTINCT nirmaan_id FROM journey_event WHERE program = 'alumni'")["nirmaan_id"])
regs = q("SELECT count(*) AS n FROM registration")["n"].iloc[0]
progs = q("SELECT * FROM programme WHERE status = 'Active' ORDER BY name")

STAGE = {"school_adoption": "Education", "skilling": "Training", "impact_hiring": "Employment",
         "alumni": "Alumni"}


def status_of(nid, ev) -> str:
    if nid in alumni:
        return "Retained"
    if ev is None:
        return "Registered"
    if pd.Timestamp(ev["event_date"]) < as_of - pd.Timedelta(days=548):
        return "Inactive"
    return {"completed": "Completed", "placed": "Placed", "dropped": "Dropped"}.get(ev["event_type"], "In progress")


lastd = last.set_index("nirmaan_id").to_dict("index")
STATUS_STYLE = {"In progress": ("#e3eef3", "#2F4A63"), "Completed": ("#edf1f4", "#5d6b77"),
                "Placed": ("#CFEAE0", "#1f4a3f"), "Retained": ("#CFEAE0", "#1f4a3f"),
                "Dropped": ("#fdecea", "#b42318"), "Inactive": ("#f4f4f4", "#7d8a95"),
                "Registered": ("#fff1df", "#7a430d")}


def status_style(v):
    bg, fg = STATUS_STYLE.get(v, ("#ffffff", "#1c2638"))
    return f"background-color:{bg};color:{fg};font-weight:600"


def why_match(form: dict, r) -> str:
    """A short, plain reason a candidate was suggested."""
    from rapidfuzz import fuzz
    bits = []
    digits = "".join(ch for ch in str(form.get("phone") or "") if ch.isdigit())[-10:]
    if digits and digits == str(r.phone or "")[-10:]:
        bits.append("Phone ✓")
    if form.get("district") and DIST.get(r.district_id) == form.get("district"):
        bits.append("District ✓")
    sim = fuzz.token_sort_ratio(str(form.get("full_name") or "").lower(), str(r.display_name or "").lower())
    same_name = "".join(sorted(str(form.get("full_name") or "").lower().split())) == \
        "".join(sorted(str(r.display_name or "").lower().split()))
    bits.append("Name ✓" if same_name else f"Name ≈ spelling variant ({form.get('full_name')} / {r.display_name})"
                if sim >= 70 else "Name differs")
    return " · ".join(bits)

directory = pd.DataFrame({
    "ID": people["nirmaan_id"],
    "Name": people["display_name"].fillna("(no name)"),
    "Age": [age_from(b) for b in people["birth_year"]],
    "District": people["district_id"].map(DIST).fillna("-"),
    "Programmes": people["programs"].map(programme_path),
    "Status": [status_of(n, lastd.get(n)) for n in people["nirmaan_id"]],
    "Last activity": [pd.Timestamp(lastd[n]["event_date"]).date() if n in lastd else None
                      for n in people["nirmaan_id"]],
    "Phone": people["phone"].map(lambda v: txt(v)),
})

n_active = len(active_ids(q("SELECT nirmaan_id, event_date FROM journey_event"), settings().as_of))
ui.metric_cards([
    {"label": "Beneficiaries", "value": f"{len(people):,}", "note": "One record per person", "accent": ACCENT["navy"]},
    {"label": "Active beneficiaries", "value": f"{n_active:,}", "note": "Activity in the last 12 months",
     "tone": "up", "accent": ACCENT["slate"]},
    {"label": "Served by 2+ programmes", "value": f"{int((people['n_programs'] >= 2).sum()):,}",
     "note": "Journeys across programmes", "accent": ACCENT["teal"]},
    {"label": "Registered in Nirmaan One", "value": f"{int(regs):,}", "note": "Added directly in this app",
     "accent": ACCENT["mint"]},
])


# ---------------------------------------------------------------- registration dialog
@st.dialog("Register beneficiary", width="large")
def register_dialog():
    st.caption("Create a unified beneficiary record. Pathways first checks whether Nirmaan has met this person "
               "before, so the new record joins their existing journey instead of starting a duplicate.")
    c = st.columns(2)
    name = c[0].text_input("Full name *", key="reg_name", placeholder="Beneficiary name")
    district = c[1].selectbox("District *", [""] + list(DIST.values()), key="reg_district")
    c = st.columns(3)
    gender = c[0].selectbox("Gender", ["Not specified", "Female", "Male", "Other"], key="reg_gender")
    dob = c[1].date_input("Date of birth", value=None, min_value=dt.date(1950, 1, 1),
                          max_value=settings().as_of, key="reg_dob", format="DD/MM/YYYY")
    age = c[2].number_input("Age (if no DOB)", 0, 90, value=None, key="reg_age", placeholder="Years")
    c = st.columns(3)
    phone = c[0].text_input("Contact number", key="reg_phone", placeholder="10-digit mobile")
    guardian = c[1].text_input("Father / guardian", key="reg_guardian")
    village = c[2].text_input("Village / area", key="reg_village")
    c = st.columns(3)
    pincode = c[0].text_input("Pincode", key="reg_pin")
    aadhaar = c[1].text_input("Aadhaar (last 4 digits only)", key="reg_aadhaar", max_chars=4)
    consent = c[2].selectbox("Consent for cross-programme sharing", ["Yes", "No", "Not asked"], key="reg_consent",
                             help="For minors, record a guardian's consent. 'No' keeps the record unlinked.")
    first = None
    if len(progs):
        opts = {"": None} | {f"{r.name} · {PROGRAM_TYPES[r.program]}": r.programme_id for r in progs.itertuples()}
        first = opts[st.selectbox("Enrol in a programme now (optional)", list(opts), key="reg_prog")]
    notes = st.text_input("Notes", key="reg_notes", placeholder="Additional information")
    form = {"full_name": name, "district": district, "gender": None if gender == "Not specified" else gender,
            "dob": dob, "age": age or None, "phone": phone, "guardian_name": guardian, "village": village,
            "pincode": pincode, "aadhaar_last4": aadhaar,
            "consent": {"Yes": "Yes", "No": "No"}.get(consent), "notes": notes}

    snapshot = repr(sorted((k, str(v)) for k, v in form.items() if k != "notes"))
    checked = st.session_state.get("reg_checked") == snapshot
    if st.button("1 · Check for existing records", icon=":material/person_search:", disabled=not (name and district)):
        try:
            with st.spinner("Comparing with every record in the registry..."):
                st.session_state["reg_cands"] = find_candidates(form)
            st.session_state["reg_checked"] = snapshot
            checked = True
        except RegistrationError as e:
            st.error(str(e))
    if not checked:
        st.caption("Fill in the name and district, then check for existing records before saving.")
        return
    cands = st.session_state.get("reg_cands", pd.DataFrame())
    likely = cands[cands["match_probability"] >= 0.5] if len(cands) else cands
    link_to = None
    if len(likely):
        k = len(likely)
        st.warning(f"Nirmaan may already know this person: {k} likely match{'es' if k != 1 else ''}.",
                   icon=":material/group:")
        show = likely.assign(Match=likely["match_probability"].map(lambda p: f"{p:.0%}"),
                             District=likely["district_id"].map(DIST).fillna("-"),
                             Programmes=likely["programs"].map(programme_path),
                             Why=[why_match(form, r) for r in likely.itertuples()])
        st.dataframe(show[["nirmaan_id", "display_name", "District", "Programmes", "Match", "Why"]].rename(
            columns={"nirmaan_id": "Nirmaan ID", "display_name": "Name"}), hide_index=True, width="stretch",
            column_config={"Why": st.column_config.TextColumn(width="large")})
        choices = ["This is a new person"] + [f"Same person as {r.nirmaan_id} · {r.display_name}"
                                              for r in likely.itertuples()]
        pick = st.radio("Decision", choices, index=1, key="reg_pick")
        if pick != choices[0]:
            link_to = pick.split()[3]
    else:
        st.success("No existing record looks like this person: a new Nirmaan ID will be created.",
                   icon=":material/check_circle:")
    if st.button(f"2 · Link to {link_to}" if link_to else "2 · Save as a new beneficiary", type="primary",
                 icon=":material/link:" if link_to else ":material/save:"):
        try:
            with st.spinner("Saving and rebuilding journeys..."):
                dismissed = likely[["source_record_id", "match_probability"]] if (len(likely) and not link_to) \
                    else None
                nid = register(form, actor(), link_to=link_to, dismissed=dismissed)
                if first:
                    enrol(first, [nid], actor())
        except (RegistrationError, ProgrammeError) as e:
            st.error(str(e))
            return
        for k in [k for k in st.session_state if k.startswith("reg_")]:
            del st.session_state[k]
        refresh()
        st.session_state["ben_flash"] = (f"{'Linked to' if link_to else 'Registered as'} {nid}", nid)
        st.rerun()


# ---------------------------------------------------------------- directory
with ui.panel(st, "directory"):
    c = st.columns([3, 1.6, 1.8, 1.6])
    term = c[0].text_input("Search", placeholder="Search name, ID, phone or district...", key="ben_q",
                           label_visibility="collapsed")
    dist = c[1].selectbox("District", ["All districts"] + sorted(DIST.values()), key="ben_d",
                          label_visibility="collapsed")
    prog = c[2].selectbox("Programme", ["All programmes", "School", "Skilling", "Hiring"], key="ben_p",
                          label_visibility="collapsed")
    status = c[3].selectbox("Status", ["All statuses", "In progress", "Completed", "Placed", "Retained", "Dropped",
                                       "Inactive", "Registered"], key="ben_s", label_visibility="collapsed")
    view = directory
    if term.strip():
        t = term.strip().lower()
        digits = "".join(ch for ch in t if ch.isdigit())
        hay = (view["Name"] + " " + view["ID"] + " " + view["District"]).str.lower()
        mask = hay.str.contains(t, regex=False)
        if len(digits) >= 4:
            mask |= view["Phone"].str.contains(digits[-10:], regex=False)
        view = view[mask]
    if dist != "All districts":
        view = view[view["District"] == dist]
    if prog != "All programmes":
        view = view[view["Programmes"].str.contains(prog)]
    if status != "All statuses":
        view = view[view["Status"] == status]
    view = view.sort_values("Last activity", ascending=False, na_position="last")

    ui.h3("Beneficiary directory", f"{len(view):,} of {len(directory):,} beneficiary records · select a row "
                                    "to open the full profile")
    styled = view.drop(columns=["Phone"]).style.map(status_style, subset=["Status"])
    ev = st.dataframe(styled, hide_index=True, width="stretch", height=520,
                      on_select="rerun", selection_mode="single-row",
                      key=f"ben_table_{abs(hash((term, dist, prog, status)))}",
                      column_config={
                          "ID": st.column_config.TextColumn("Beneficiary ID", width="small"),
                          "Name": st.column_config.TextColumn(width="medium"),
                          "Age": st.column_config.TextColumn(width="small"),
                          "Programmes": st.column_config.TextColumn(width="medium"),
                          "Status": st.column_config.TextColumn(width="medium"),
                          "Last activity": st.column_config.DateColumn(format="DD MMM YYYY", width="medium")})
    sel = [i for i in ev.selection.rows if i < len(view)]
    if sel:
        goto("profile", profile_nid=view.iloc[sel[0]]["ID"], profile_query="")

if st.session_state.pop("_open_register", False):
    register_dialog()

if flash := st.session_state.pop("ben_flash", None):
    st.toast(flash[0], icon=":material/check_circle:")
    st.success(f"{flash[0]}. Their profile is ready under **Beneficiary Profile**.", icon=":material/check_circle:")
    st.session_state["profile_nid"] = flash[1]
    st.session_state["profile_query"] = ""
    nav_link("profile", "Open their profile →")
