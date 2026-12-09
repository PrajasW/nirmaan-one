"""Settings: organization details, matching thresholds and the eligibility rules programme managers can edit."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402
import yaml  # noqa: E402

import ui  # noqa: E402
from common import actor, page_header, refresh, require, safe_last_run, setup  # noqa: E402
from pathways import db  # noqa: E402
from pathways.config import CONFIG_DIR, settings  # noqa: E402
from pathways.pipeline import rebuild  # noqa: E402

setup("Settings", ":material/settings:")
page_header("Platform Settings", "Organization details, matching thresholds and next-stage eligibility rules.")
require("settings")
s = settings()
run = safe_last_run() or {}
RULES = CONFIG_DIR / "rules.yaml"

c1, c2 = st.columns(2, gap="medium")
with ui.panel(c1, "org"):
    ui.h3("Organization")
    st.text_input("Organization name", value=st.session_state.get("_org", "Nirmaan Organization"), key="org_name",
                  on_change=lambda: st.session_state.update(_org=st.session_state["org_name"]))
    st.text_input("Data as of", value=str(s.as_of), disabled=True,
                  help="Every 'months ago' in the rules counts back from this date. Change `as_of` in "
                       "config/settings.yaml before loading real sheets.")
    st.caption("Synthetic data only. Put real authentication in front of the app before using real data.")
with ui.panel(c2, "thresholds"):
    ui.h3("Matching thresholds", "Set when Pathways runs (Data Sources), so there is one place to change them")
    ui.html_block(ui.tiles([("Auto-link at or above", f"{float(run.get('auto_link', s.auto_link)):.3f}"),
                            ("Send to review at or above", f"{float(run.get('review_floor', s.review_floor)):.2f}")],
                           cols=2))
    st.caption("Pairs between the two thresholds go to Match Review. Pairs whose given names differ always go to a "
               "person, whatever their score.")

PARAM_LABELS = {"exit_classes": "Classes after which leavers qualify", "age_min": "Minimum age", "age_max": "Maximum age",
                "lookback_months": "Look back (months)", "days_without_placement": "Days without a job",
                "grace_days": "Grace period (days)"}

with ui.panel(st, "rules"):
    ui.h3("Next-stage eligibility rules", "Change the numbers, owner team, due days or switch a rule off. Saving "
          "writes config/rules.yaml and re-checks every journey.")
    raw = yaml.safe_load(RULES.read_text())
    edits = {}
    for rule in raw["rules"]:
        with st.expander(f"{'●' if rule['active'] else '○'}  {rule['name']}: {rule['description']}"):
            c = st.columns(4)
            params = {}
            for i, (k, v) in enumerate(rule["params"].items()):
                col = c[i % 4]
                label = PARAM_LABELS.get(k, k.replace("_", " ").capitalize())
                if isinstance(v, list):
                    params[k] = col.multiselect(label, list(range(1, 13)), default=v, key=f"r_{rule['id']}_{k}")
                else:
                    params[k] = int(col.number_input(label, 0, 1000, int(v), key=f"r_{rule['id']}_{k}"))
            c = st.columns([2, 1, 1])
            owner = c[0].text_input("Referral goes to", rule["owner_team"], key=f"r_{rule['id']}_owner")
            due = int(c[1].number_input("Due in (days)", 1, 365, int(rule["due_days"]), key=f"r_{rule['id']}_due"))
            active = c[2].toggle("Active", bool(rule["active"]), key=f"r_{rule['id']}_active")
            edits[rule["id"]] = {"params": params, "owner_team": owner.strip() or rule["owner_team"],
                                 "due_days": due, "active": bool(active)}
    if st.button("Save rules", type="primary", icon=":material/save:"):
        changed = []
        for rule in raw["rules"]:
            new = edits[rule["id"]]
            if any(rule[k] != v for k, v in new.items()):
                changed.append(rule["id"])
                rule.update(new)
        bad = [r["name"] for r in raw["rules"] if "exit_classes" in r["params"] and not r["params"]["exit_classes"]]
        if bad:
            st.error(f"Not saved: choose at least one class for {', '.join(bad)}.")
        elif not changed:
            st.info("Nothing changed.")
        else:
            header = "".join(line + "\n" for line in RULES.read_text().splitlines() if line.startswith("#"))
            RULES.write_text(header + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True))
            db.audit(actor(), "edit_rules", "rule", ",".join(changed), {"rules": changed})
            with st.spinner("Re-checking every journey against the new rules..."):
                rebuild(actor=actor())
            refresh()
            st.toast(f"Saved {len(changed)} rule(s)")
            st.rerun()
