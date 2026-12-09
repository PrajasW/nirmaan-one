"""Match review: a person decides the pairs the model is unsure about."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import math  # noqa: E402
import re  # noqa: E402

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import (ACCENT, DIVERGING, INK_2, PROGRAM_LABELS, actor, chart, district_names, do,  # noqa: E402
                    page_header, q, txt, require, require_registry, school_names, setup, style)
from pathways.config import settings  # noqa: E402
from pathways.matching import COMPARISON_LABELS, level_labels  # noqa: E402
from pathways.pipeline import record_review, rematch, undo_decision  # noqa: E402

setup("Match Review", ":material/join_inner:")
page_header("Match Review", "Pairs the model is unsure about. A wrong merge mixes up two people's histories, so a "
            "person decides. Every decision is saved, re-applied on every run, and used to re-tune the model.")
require("review")
run = require_registry()
s = settings()


review = q("SELECT * FROM match_review")
pending = review[review["decision"].isna()].sort_values("match_probability", ascending=False)
decided = review[review["decision"].notna()].sort_values("reviewed_at", ascending=False)
skipped = st.session_state.setdefault("skipped_pairs", [])

acc = run.get("accuracy") or {}
ui.metric_cards([
    {"label": "Waiting for review", "value": f"{len(pending):,}", "accent": ACCENT["action"], "tone": "warn",
     "note": "Uncertain pairs"},
    {"label": "Decided: same person", "value": f"{int((decided['decision'] == 'same').sum()):,}",
     "accent": ACCENT["slate"]},
    {"label": "Decided: different people", "value": f"{int((decided['decision'] == 'different').sum()):,}",
     "accent": ACCENT["teal"]},
    {"label": "Precision", "value": f"{acc['precision']:.1%}" if acc else "n/a", "accent": ACCENT["navy"],
     "note": "Linked pairs that are truly one person"},
    {"label": "Recall", "value": f"{acc['recall']:.1%}" if acc else "n/a", "accent": ACCENT["mint"],
     "note": "True pairs that are linked"},
])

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

    pair_panel = ui.panel(st, "pair")
    held = ("the given names differ, so a person always decides even though the other fields agree"
            if pair["match_probability"] >= run["auto_link"] else
            f"its match probability is between the review threshold ({run['review_floor']:.2f}) and the "
            f"auto-link threshold ({run['auto_link']:.2f})")
    with pair_panel:
        ui.h3(f"Are these the same person? · match probability {pair['match_probability']:.2f}",
              f"Held for review because {held}.")

    def val(r, col):
        return txt(r.get(col), "")

    def name(r):
        return val(r, "f_full_name") or f"{val(r, 'f_first_name')} {val(r, 'f_last_name')}".strip()

    def dob(r):
        return val(r, "f_dob") or (f"age {val(r, 'f_age')}" if val(r, "f_age") else "") or (
            f"Class {val(r, 'f_class')} in {val(r, 'f_academic_year')}" if val(r, "f_class") else "")

    rows = [
        ("Programme", PROGRAM_LABELS.get(L["program"], L["program"]), PROGRAM_LABELS.get(R["program"], R["program"])),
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
        ("Programme ID", val(L, "f_local_id"), val(R, "f_local_id")),
        ("Currently part of", L["nirmaan_id"], R["nirmaan_id"]),
    ]
    groups = q("SELECT nirmaan_id, count(*) AS n FROM link WHERE nirmaan_id IN (?, ?) GROUP BY 1",
               (L["nirmaan_id"], R["nirmaan_id"])).set_index("nirmaan_id")["n"].to_dict()
    b1, b2, b3, b4 = pair_panel.columns([1.2, 1.5, 1, 2.3])
    b4.caption(f"**Same** joins {L['nirmaan_id']} ({groups.get(L['nirmaan_id'], 1)} rows) with "
               f"{R['nirmaan_id']} ({groups.get(R['nirmaan_id'], 1)} rows).")
    if b1.button("Same person", type="primary", icon=":material/link:", width="stretch"):
        do("Re-linking...", record_review, pair["pair_key"], "same", actor())
    if b2.button("Different people", icon=":material/link_off:", width="stretch"):
        do("Re-linking...", record_review, pair["pair_key"], "different", actor())
    if b3.button("Skip", icon=":material/skip_next:", width="stretch"):
        skipped.append(pair["pair_key"])
        st.rerun()

    def norm(v):
        return re.sub(r"[^a-z0-9]", "", str(v).lower())

    # compare the standardised values (what the model compares), but show the text as entered
    STD = {"Name as entered": ("name_key",), "Gender": ("gender_std",), "DOB / age": ("dob_std", "birth_year"),
           "Phone": ("phone_std",), "Father / guardian": ("guardian_given",), "School": ("school_id", "f_school"),
           "Village / area": ("village_std",), "District": ("district_id",), "Pincode": ("pincode_std",),
           "Aadhaar last 4": ("aadhaar4",), "Programme ID": ("f_local_id",)}

    def std_value(r, field):
        for col in STD[field]:
            v = txt(r.get(col), "")
            if v:
                return norm(v)
        return ""

    table = pd.DataFrame(rows, columns=["Field", "Record A", "Record B"])
    verdict = {f: ("missing" if not (std_value(L, f) and std_value(R, f)) else
                   "same" if std_value(L, f) == std_value(R, f) else "different") for f in STD}

    def shade(row):
        v = verdict.get(row["Field"])
        css = {"missing": "background-color:#f4f6f8;color:#7d8a95", "same": "background-color:#e6f4ee",
               "different": "background-color:#fff1df"}.get(v, "")
        return [""] + [css, css]

    pair_panel.dataframe(table.style.apply(shade, axis=1), hide_index=True, width="stretch",
                         height=36 * len(rows) + 40)
    pair_panel.caption("Green: the same once standardised (e.g. M = Male, Nalgonda Dist = Nalgonda) · amber: "
                       "different · grey: missing on one side.")

    # ---- evidence
    if not cand.empty and s.model_path.exists():
        with ui.panel(st, "evidence"):
            ui.h3("Why the model is unsure", "Evidence from each field: teal supports the same person, red supports "
                  "different people")
            labels = level_labels()
            cr = cand.iloc[0]
            ev = []
            for comp, lbl in COMPARISON_LABELS.items():
                g = cr.get(f"gamma_{comp}")
                if g is None or pd.isna(g):
                    continue
                w = float(cr.get(f"mw_{comp}", 0) or 0) + float(cr.get(f"mw_tf_adj_{comp}", 0) or 0)
                ev.append({"Field": lbl.replace("Program", "Programme"),
                       "Finding": labels.get(comp, {}).get(int(g), str(g)).replace("program", "programme"),
                           "Weight": round(w, 2)})
            ev = pd.DataFrame(ev)
            ev_plot = ev[ev["Finding"] != "Missing on one side"].sort_values("Weight")
            fig = go.Figure(go.Bar(
                x=ev_plot["Weight"], y=ev_plot["Field"] + " · " + ev_plot["Finding"], orientation="h",
                marker_color=[DIVERGING["pos"] if w >= 0 else DIVERGING["neg"] for w in ev_plot["Weight"]],
                text=[f"{w:+.1f}" for w in ev_plot["Weight"]], textposition="outside", cliponaxis=False,
                textfont=dict(color=INK_2), hovertemplate="%{y}<br>evidence %{x:+.2f}<extra></extra>"))
            style(fig, height=60 + 34 * len(ev_plot))
            fig.add_vline(x=0, line_color="#c2c2c2", line_width=1)
            fig.update_xaxes(title="Evidence score (log2 odds): right = same person, left = different people")
            chart(fig, ev, key="evidence")
            total = float(cr["match_weight"])
            st.caption(f"Total evidence score {total:+.1f} (including how rarely two random rows match) "
                       f"→ probability {1 / (1 + 2 ** -total):.3f}. Fields missing on either side add nothing.")

# ---- learn
learn = ui.panel(st, "learn")
with learn:
    ui.h3("Learn from decisions", "Reviewer decisions are re-applied on every run and can re-tune the model")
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
        who = q("SELECT source_record_id, program, coalesce(f_full_name, trim(coalesce(f_first_name, '') || ' ' || "
                "coalesce(f_last_name, ''))) AS nm FROM source_record")
        label = {r.source_record_id: f"{txt(r.nm, '(no name)')} ({PROGRAM_LABELS.get(r.program, r.program)})"
                 for r in who.itertuples()}
        verb = {"same": "same person", "different": "different people"}
        entries, seen = [], set()
        for d in decided.itertuples():
            if d.method == "unlink":
                group = decided[(decided["method"] == "unlink") & (decided["reviewed_at"] == d.reviewed_at)]
                if d.reviewed_at in seen:
                    continue
                seen.add(d.reviewed_at)
                ids = pd.concat([group["source_record_id_l"], group["source_record_id_r"]]).value_counts()
                row = ids.index[0] if len(group) > 1 else d.source_record_id_l
                text = f"Unlinked {label.get(row, row)} from {len(group)} other row(s)"
            else:
                prob = f"{d.match_probability:.2f}" if not pd.isna(d.match_probability) else "n/a"
                text = (f"{label.get(d.source_record_id_l, d.source_record_id_l)} ↔ "
                        f"{label.get(d.source_record_id_r, d.source_record_id_r)} · **{verb.get(d.decision, d.decision)}**"
                        f" · probability {prob}" + (" · at registration" if d.method == "enrolment" else ""))
            entries.append((d.pair_key, f"{text} · by {txt(d.reviewed_by)}"))
            if len(entries) == 8:
                break
        for pair_key, text in entries:
            a, b = st.columns([6, 1])
            a.markdown(text)
            if b.button("Undo", key=f"undo_{pair_key}"):
                do("Undoing...", undo_decision, pair_key, actor())
