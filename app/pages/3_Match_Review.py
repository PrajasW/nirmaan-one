"""Match review: a person decides the pairs the model is unsure about."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import math  # noqa: E402

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from common import (DIVERGING, INK_2, PROGRAM_LABELS, actor, chart, district_names, do, q, txt,  # noqa: E402
                    require, require_registry, school_names, setup, style)
from pathways.config import settings  # noqa: E402
from pathways.matching import COMPARISON_LABELS, level_labels  # noqa: E402
from pathways.pipeline import record_review, rematch, undo_decision  # noqa: E402

setup("Match review", ":material/compare:")
require("review")
run = require_registry()
s = settings()

st.title("Match review")
st.caption("Pairs the model is unsure about. A wrong merge mixes up two people's histories, so a person decides. "
           "Every decision is saved, re-applied on every run, and used to re-tune the model.")

review = q("SELECT * FROM match_review")
pending = review[review["decision"].isna()].sort_values("match_probability", ascending=False)
decided = review[review["decision"].notna()].sort_values("reviewed_at", ascending=False)
skipped = st.session_state.setdefault("skipped_pairs", [])

c = st.columns(4)
c[0].metric("Waiting for review", len(pending))
c[1].metric("Decided: same person", int((decided["decision"] == "same").sum()))
c[2].metric("Decided: different people", int((decided["decision"] == "different").sum()))
acc = run.get("accuracy") or {}
c[3].metric("Current precision / recall", f"{acc['precision']:.1%} / {acc['recall']:.1%}" if acc else "n/a")

queue = pending[~pending["pair_key"].isin(skipped)]
if queue.empty and len(pending):
    st.info("You skipped every remaining pair.")
    if st.button("Show skipped pairs again"):
        st.session_state["skipped_pairs"] = []
        st.rerun()
elif queue.empty:
    st.success("Nothing to review. Every uncertain pair has been decided.", icon=":material/task_alt:")

if not queue.empty:
    pair = queue.iloc[0]
    l_id, r_id = pair["source_record_id_l"], pair["source_record_id_r"]
    recs = q("SELECT s.*, l.nirmaan_id FROM source_record s JOIN link l USING (source_record_id) "
             "WHERE source_record_id IN (?, ?)", (l_id, r_id)).set_index("source_record_id")
    cand = q("SELECT * FROM match_candidate WHERE source_record_id_l = ? AND source_record_id_r = ?", (l_id, r_id))
    if cand.empty:
        cand = q("SELECT * FROM match_candidate WHERE source_record_id_l = ? AND source_record_id_r = ?", (r_id, l_id))
    L, R = recs.loc[l_id], recs.loc[r_id]
    DIST, SCH = district_names(), school_names()

    st.divider()
    st.markdown(f"#### Are these the same person? · match probability **{pair['match_probability']:.2f}**")

    def val(r, col):
        return txt(r.get(col), "")

    def name(r):
        return val(r, "f_full_name") or f"{val(r, 'f_first_name')} {val(r, 'f_last_name')}".strip()

    def dob(r):
        return val(r, "f_dob") or (f"age {val(r, 'f_age')}" if val(r, "f_age") else "") or (
            f"Class {val(r, 'f_class')} in {val(r, 'f_academic_year')}" if val(r, "f_class") else "")

    rows = [
        ("Program", PROGRAM_LABELS.get(L["program"], L["program"]), PROGRAM_LABELS.get(R["program"], R["program"])),
        ("Sheet row", f"{L['source_sheet']} {L['row_ref']}", f"{R['source_sheet']} {R['row_ref']}"),
        ("Name as entered", name(L), name(R)),
        ("Gender", val(L, "f_gender"), val(R, "f_gender")),
        ("DOB / age", dob(L), dob(R)),
        ("Phone", val(L, "f_phone"), val(R, "f_phone")),
        ("Father / guardian", val(L, "f_guardian_name"), val(R, "f_guardian_name")),
        ("School", val(L, "f_school"), val(R, "f_school")),
        ("Village / area", val(L, "f_village"), val(R, "f_village")),
        ("District", val(L, "f_district"), val(R, "f_district")),
        ("Pincode", val(L, "f_pincode"), val(R, "f_pincode")),
        ("Aadhaar last 4", val(L, "aadhaar4"), val(R, "aadhaar4")),
        ("Program ID", val(L, "f_local_id"), val(R, "f_local_id")),
        ("Currently part of", L["nirmaan_id"], R["nirmaan_id"]),
    ]
    st.dataframe(pd.DataFrame(rows, columns=["Field", "Record A", "Record B"]), hide_index=True,
                 width="stretch", height=36 * len(rows) + 40)

    groups = q("SELECT nirmaan_id, count(*) AS n FROM link WHERE nirmaan_id IN (?, ?) GROUP BY 1",
               (L["nirmaan_id"], R["nirmaan_id"])).set_index("nirmaan_id")["n"].to_dict()
    st.caption(f"Choosing **Same** joins {L['nirmaan_id']} ({groups.get(L['nirmaan_id'], 1)} rows) with "
               f"{R['nirmaan_id']} ({groups.get(R['nirmaan_id'], 1)} rows).")

    b1, b2, b3, _ = st.columns([1, 1, 1, 3])
    if b1.button("Same person", type="primary", icon=":material/link:", width="stretch"):
        do("Re-linking...", record_review, pair["pair_key"], "same", actor())
    if b2.button("Different people", icon=":material/link_off:", width="stretch"):
        do("Re-linking...", record_review, pair["pair_key"], "different", actor())
    if b3.button("Skip", icon=":material/skip_next:", width="stretch"):
        skipped.append(pair["pair_key"])
        st.rerun()

    # ---- evidence
    if not cand.empty and s.model_path.exists():
        st.subheader("Why the model is unsure")
        labels = level_labels()
        cr = cand.iloc[0]
        ev = []
        for comp, lbl in COMPARISON_LABELS.items():
            g = cr.get(f"gamma_{comp}")
            if g is None or pd.isna(g):
                continue
            w = float(cr.get(f"mw_{comp}", 0) or 0) + float(cr.get(f"mw_tf_adj_{comp}", 0) or 0)
            ev.append({"Field": lbl, "Finding": labels.get(comp, {}).get(int(g), str(g)),
                       "Weight": round(w, 2)})
        ev = pd.DataFrame(ev)
        ev_plot = ev[ev["Finding"] != "Missing on one side"].sort_values("Weight")
        fig = go.Figure(go.Bar(
            x=ev_plot["Weight"], y=ev_plot["Field"] + " · " + ev_plot["Finding"], orientation="h",
            marker_color=[DIVERGING["pos"] if w >= 0 else DIVERGING["neg"] for w in ev_plot["Weight"]],
            text=[f"{w:+.1f}" for w in ev_plot["Weight"]], textposition="outside", cliponaxis=False,
            textfont=dict(color=INK_2), hovertemplate="%{y}<br>weight %{x:+.2f} bits<extra></extra>"))
        style(fig, height=60 + 34 * len(ev_plot))
        fig.add_vline(x=0, line_color="#c2c2c2", line_width=1)
        fig.update_xaxes(title="Match weight (bits): blue supports same person, red supports different")
        chart(fig, ev, key="evidence")
        total = float(cr["match_weight"])
        st.caption(f"Total match weight {total:+.1f} bits (including the prior that two random rows match) "
                   f"→ probability {1 / (1 + 2 ** -total):.3f}. Fields missing on either side add nothing.")

# ---- learn
st.divider()
st.subheader("Learn from decisions")
same = decided[decided["decision"] == "same"]
diff = decided[decided["decision"] == "different"]
if len(decided):
    lo_same = same["match_probability"].min() if len(same) else None
    hi_diff = diff["match_probability"].max() if len(diff) else None
    msg = []
    if lo_same is not None and not math.isnan(lo_same):
        msg.append(f"reviewers confirmed matches down to probability **{lo_same:.2f}**")
    if hi_diff is not None and not math.isnan(hi_diff):
        msg.append(f"rejected pairs up to **{hi_diff:.2f}**")
    if msg:
        st.markdown("So far " + " and ".join(msg) + f". Current auto-link threshold: **{run['auto_link']:.2f}**.")
need = s.min_same_labels_to_retrain
c1, c2 = st.columns([2, 3])
retrain = c1.button("Re-estimate the model with these decisions", icon=":material/model_training:",
                    disabled=len(same) < need)
c2.caption(f"Uses the {len(same)} confirmed matches to seed the model's field weights before EM refines them "
           f"(needs at least {need}).")
if retrain:
    # re-scores the rows already in the registry; never re-reads (or swaps in) sheets
    do("Re-training Splink and re-linking...", rematch, retrain=True, actor=actor())

if len(decided):
    st.markdown("**Recent decisions**")
    # An unlink is stored as one "different" pair per other row in the group: show it once.
    entries, seen = [], set()
    for d in decided.itertuples():
        if d.method == "unlink":
            group = decided[(decided["method"] == "unlink") & (decided["reviewed_at"] == d.reviewed_at)]
            if d.reviewed_at in seen:
                continue
            seen.add(d.reviewed_at)
            ids = pd.concat([group["source_record_id_l"], group["source_record_id_r"]]).value_counts()
            row = ids.index[0] if len(group) > 1 else d.source_record_id_l
            text = f"Unlinked `{row}` from {len(group)} other row(s)"
        else:
            prob = f"{d.match_probability:.2f}" if not pd.isna(d.match_probability) else "n/a"
            text = (f"`{d.source_record_id_l}` ↔ `{d.source_record_id_r}` · **{d.decision}** · "
                    f"probability {prob}")
        entries.append((d.pair_key, f"{text} · by {txt(d.reviewed_by)}"))
        if len(entries) == 8:
            break
    for pair_key, text in entries:
        a, b = st.columns([6, 1])
        a.markdown(text)
        if b.button("Undo", key=f"undo_{pair_key}"):
            do("Undoing...", undo_decision, pair_key, actor())
