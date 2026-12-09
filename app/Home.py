"""Nirmaan Pathways: home. Load the program sheets, run linkage, see the headline result."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import PROGRAM_LABELS, can, refresh, setup  # noqa: E402
from pathways import db  # noqa: E402
from pathways.config import settings  # noqa: E402
from pathways.ingest import SheetError, canonical_fields, load_sheet  # noqa: E402
from pathways.pipeline import last_run, run_pipeline  # noqa: E402

setup("Home")
s = settings()

st.title("Nirmaan Pathways")
st.markdown("One record per person across **School Adoption**, **Skill Development** and **Impact Hiring**: "
            "the full journey, and who is ready for the next stage of support.")

run = last_run()


def kpis(m: dict) -> None:
    a = m.get("accuracy") or {}
    c = st.columns(5)
    c[0].metric("Program rows in", f"{m['rows']:,}", help="Rows across all program sheets, with no shared ID.")
    c[1].metric("Unique people out", f"{m['people']:,}",
                delta=f"-{m['rows'] - m['people']:,} duplicate rows", delta_color="off")
    c[2].metric("In 2+ programs", f"{m['multi_program_people']:,}",
                help="People whose rows were found in more than one program.")
    if a:
        c[3].metric("Match precision / recall", f"{a['precision']:.0%} / {a['recall']:.0%}",
                    help=f"Against the synthetic answer key: {a['predicted_people']} IDs for {a['true_people']} "
                         f"real people; {a['over_merged_ids']} over-merged, {a['split_people']} split. "
                         f"Excludes {a['opted_out_rows']} rows whose owners declined data sharing.")
    else:
        c[3].metric("Match precision / recall", "n/a", help="No answer key for these sheets.")
    c[4].metric("Open referrals", f"{m['referrals_open']:,}", help="Flagged people not yet contacted.")


if run:
    kpis(run)
    st.caption(f"Pairs scored by Splink: {run['pairs_scored']:,} · auto-linked at ≥ {run['auto_link']:.2f} · "
               f"{run['review_pending']} uncertain pairs waiting for review · {run['review_decided']} decided by people")

if not can("run"):
    if not run:
        st.info("The registry has not been built yet. Ask the M&E team to run Pathways.")
    st.stop()

st.divider()
st.subheader("1 · Program sheets")
source = st.radio("Data source", ["Demo sheets (synthetic)", "Upload Excel / CSV"], horizontal=True,
                  label_visibility="collapsed")

loads = []
if source.startswith("Demo"):
    paths = s.default_sheet_paths()
    missing = [p for p in paths.values() if not p.exists()]
    if missing:
        st.warning("Demo sheets not found. Generate them below.")
    else:
        cols = st.columns(3)
        for col, (program, path) in zip(cols, paths.items()):
            try:
                load = load_sheet(path, program)
            except SheetError as e:
                col.error(str(e))
                continue
            loads.append(load)
            with col:
                st.markdown(f"**{PROGRAM_LABELS[program]}** · `{path.name}`")
                st.caption(f"{len(load.raw):,} rows · {len(load.raw.columns)} columns · no common ID")
                st.dataframe(load.raw.head(8), hide_index=True, height=230, width="stretch")
    with st.expander("Regenerate synthetic demo data"):
        st.caption("Writes new sheets and a new hidden answer key, and resets the registry "
                   "(review decisions and referral statuses are cleared).")
        c1, c2, c3 = st.columns([1, 1, 2])
        n = c1.number_input("People", 100, 3000, 500, step=50)
        seed = c2.number_input("Seed", 0, 10_000, 42)
        if c3.button("Generate", icon=":material/refresh:"):
            from pathways.synth import generate
            with st.spinner("Generating..."):
                generate(int(n), int(seed))
                if s.db_path.exists():
                    s.db_path.unlink()
                if s.model_path.exists():
                    s.model_path.unlink()
            refresh()
            st.rerun()
else:
    st.caption("Upload one file per program. Headers are mapped to standard fields automatically; "
               "fix anything wrong in the mapping table before running.")
    cols = st.columns(3)
    for col, program in zip(cols, PROGRAM_LABELS):
        if program == "alumni":
            continue
        with col:
            f = st.file_uploader(PROGRAM_LABELS[program], type=["xlsx", "xls", "csv"], key=f"up_{program}")
            if f is not None:
                try:
                    load = load_sheet(f, program, filename=f.name)
                except SheetError as e:
                    st.error(str(e))
                    continue
                if load.raw.empty:
                    st.warning(f"{f.name} has headers but no rows; it will be skipped.")
                    continue
                loads.append(load)
                st.caption(f"{len(load.raw):,} rows")

if loads:
    with st.expander("Column mapping (sheet header → standard field)", expanded=source.startswith("Upload")):
        options = ["(ignore)"] + canonical_fields()
        tabs = st.tabs([PROGRAM_LABELS[l.program] for l in loads])
        for tab, load in zip(tabs, loads):
            with tab:
                m = pd.DataFrame({"Sheet header": list(load.mapping),
                                  "Standard field": [v or "(ignore)" for v in load.mapping.values()],
                                  "Example": [next((str(v) for v in load.raw[c] if str(v).strip()), "")
                                              for c in load.mapping]})
                edited = st.data_editor(
                    m, hide_index=True, width="stretch", key=f"map_{load.program}_{load.source_sheet}",
                    disabled=["Sheet header", "Example"],
                    column_config={"Standard field": st.column_config.SelectboxColumn(options=options, required=True)})
                load.mapping = {h: (None if f == "(ignore)" else f)
                                for h, f in zip(edited["Sheet header"], edited["Standard field"])}
                ignored = [h for h, f in load.mapping.items() if f is None]
                if ignored:
                    st.caption("Not used for matching or journeys: " + ", ".join(f"`{h}`" for h in ignored)
                               + ". Map any of these to a standard field if they hold identity or program data.")
                if not any(f in ("full_name", "first_name") for f in load.mapping.values()):
                    st.warning("No column is mapped to a name (full_name or first_name); this sheet cannot be "
                               "matched until one is.")

st.subheader("2 · Run Pathways")
c1, c2, c3 = st.columns([2, 2, 3])
def _clamp(v, lo, hi):
    return min(hi, max(lo, float(v)))


auto_link = c1.slider("Auto-link at or above", 0.50, 0.995,
                      _clamp(run["auto_link"] if run else s.auto_link, 0.50, 0.995), 0.005, format="%.3f",
                      help="Pairs at or above this match probability link automatically (unless the given "
                           "names differ, which always goes to a person).")
review_floor = c2.slider("Send to review at or above", 0.05, 0.95,
                         _clamp(run["review_floor"] if run else s.review_floor, 0.05, 0.95), 0.05, help="Between this and the auto-link threshold, a person decides.")
retrain = c3.checkbox("Re-estimate the match model", value=not s.model_path.exists(),
                      help="Learns field weights from the data (Splink EM). With 20+ 'Same' review decisions "
                           "it also learns from reviewers.")
if review_floor >= auto_link:
    st.error("The review threshold must be below the auto-link threshold.")
elif st.button("Run Pathways", type="primary", icon=":material/play_arrow:", disabled=not loads):
    try:
        with st.spinner("Standardising, matching with Splink, clustering, building journeys, checking rules..."):
            m = run_pipeline(loads, retrain=retrain, auto_link=auto_link, review_floor=review_floor,
                             actor=st.session_state.get("_actor", "demo.user"))
    except Exception as e:  # noqa: BLE001 - shown to the person who uploaded the sheets
        st.error(f"Pathways could not run on these sheets: {e}", icon=":material/error:")
    else:
        refresh()
        note = f" Note: {m['model']['fallback']}." if m.get("model", {}).get("fallback") else ""
        st.session_state["home_flash"] = f"{m['rows']:,} rows → {m['people']:,} people in {m['seconds']}s.{note}"
        st.rerun()
if flash := st.session_state.pop("home_flash", None):
    st.success(flash)

if run and db.table_exists("person"):
    st.divider()
    st.subheader("Where to next")
    c = st.columns(4)
    c[0].page_link("pages/1_Profile.py", label="Find a person", icon=":material/person_search:")
    c[1].page_link("pages/2_Referrals.py", label="Referral queue", icon=":material/assignment_ind:")
    c[2].page_link("pages/3_Match_Review.py", label=f"Review {run['review_pending']} uncertain matches",
                   icon=":material/compare:")
    c[3].page_link("pages/4_Dashboard.py", label="Impact dashboard", icon=":material/monitoring:")
