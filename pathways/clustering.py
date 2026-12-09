"""Turn scored pairs into people: one Nirmaan ID per group of linked rows.

Edges are merged strongest first. Groups are never merged when that would put
two rows together that must stay apart:
  * a reviewer marked the pair "Different" (or unlinked a row),
  * both rows carry an exclusive identifier with different values, such as two
    admission numbers from the same school register.
A reviewer's "Same" always links. Pairs whose given names differ are never linked
automatically: siblings share phone, surname, guardian and address, so those go
to a reviewer however high the score.
"""
from __future__ import annotations

import hashlib
from collections import Counter

import pandas as pd


class ConstrainedUnionFind:
    def __init__(self, nodes, exclusive: dict[str, dict] | None = None):
        self.parent = {n: n for n in nodes}
        self.members = {n: {n} for n in nodes}
        self.cannot: dict[str, set[str]] = {n: set() for n in nodes}
        # per group: exclusive key -> value, e.g. ("admission", "SCH07") -> "SCH07/22/590"
        self.attrs: dict[str, dict] = {n: dict((exclusive or {}).get(n, {})) for n in nodes}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def forbid(self, a, b):
        self.cannot[a].add(b)
        self.cannot[b].add(a)

    def can_merge(self, ra, rb) -> bool:
        a, b = self.attrs[ra], self.attrs[rb]
        if any(k in b and b[k] != v for k, v in a.items()):
            return False
        small, big = sorted([self.members[ra], self.members[rb]], key=len)
        return not any(self.cannot[m] & big for m in small)

    def union(self, a, b) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        if not self.can_merge(ra, rb):
            return False
        if len(self.members[ra]) < len(self.members[rb]):
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.members[ra] |= self.members.pop(rb)
        self.attrs[ra].update(self.attrs.pop(rb))
        return True


def nirmaan_id(member_ids) -> str:
    """Stable ID: derived from the group's smallest source row, so it survives re-runs."""
    anchor = min(member_ids)
    return "NRM-" + hashlib.sha1(anchor.encode()).hexdigest()[:6].upper()


def exclusive_keys(records: pd.DataFrame) -> dict[str, dict]:
    """Identifiers that belong to exactly one person: a school's admission number."""
    out: dict[str, dict] = {}
    sa = records[(records["program"] == "school_adoption") & records["school_id"].notna()
                 & records["f_local_id"].notna()]
    for rid, sch, adm in zip(sa["source_record_id"], sa["school_id"], sa["f_local_id"]):
        out[rid] = {("admission", sch): str(adm).strip().upper()}
    return out


def auto_linkable(pred: pd.DataFrame) -> pd.Series:
    """Pairs allowed to link without a reviewer: given names must not disagree."""
    if "gamma_given_name" not in pred.columns:
        return pd.Series(True, index=pred.index)
    return pred["gamma_given_name"] != 0


def cluster(record_ids: list[str], pred: pd.DataFrame, decisions: pd.DataFrame,
            auto_link: float, review_floor: float, exclusive: dict[str, dict] | None = None):
    """Return (assignment, review_queue).

    assignment: source_record_id, nirmaan_id, match_score, method
    review_queue: undecided pairs between review_floor and auto_link (or above it
    but not auto-linkable) that still sit in different groups.
    """
    uf = ConstrainedUnionFind(record_ids, exclusive)
    known = set(record_ids)
    decisions = decisions if decisions is not None else pd.DataFrame(
        columns=["source_record_id_l", "source_record_id_r", "decision"])
    decided = decisions[decisions["decision"].notna()]
    for r in decided[decided["decision"] == "different"].itertuples():
        if r.source_record_id_l in known and r.source_record_id_r in known:
            uf.forbid(r.source_record_id_l, r.source_record_id_r)

    best: dict[str, tuple[float, str]] = {}

    def note(rid, score, method):
        if rid not in best or score > best[rid][0]:
            best[rid] = (score, method)

    # reviewer "same" first, then automatic links, strongest first
    for r in decided[decided["decision"] == "same"].itertuples():
        a, b = r.source_record_id_l, r.source_record_id_r
        if a in known and b in known and uf.union(a, b):
            note(a, 1.0, "reviewed")
            note(b, 1.0, "reviewed")
    linkable = auto_linkable(pred)
    auto = pred[(pred["match_probability"] >= auto_link) & linkable].sort_values(
        "match_probability", ascending=False)
    for a, b, p in zip(auto["source_record_id_l"], auto["source_record_id_r"], auto["match_probability"]):
        if uf.union(a, b):
            note(a, float(p), "auto")
            note(b, float(p), "auto")

    groups: dict[str, list[str]] = {}
    for rid in record_ids:
        groups.setdefault(uf.find(rid), []).append(rid)
    rows = []
    used: set[str] = set()
    for members in groups.values():
        nid = nirmaan_id(members)
        while nid in used:  # vanishingly rare hash collision
            nid = nirmaan_id([nid + members[0]])
        used.add(nid)
        for m in members:
            score, method = best.get(m, (None, "single"))
            if len(members) == 1:
                score, method = None, "single"
            rows.append({"source_record_id": m, "nirmaan_id": nid, "match_score": score, "method": method})
    assign = pd.DataFrame(rows)

    # review queue
    decided_keys = set(zip(decided["source_record_id_l"], decided["source_record_id_r"]))
    band = pred[(pred["match_probability"] >= review_floor)
                & ((pred["match_probability"] < auto_link) | ~linkable)]
    queue = []
    for r in band.itertuples(index=False):
        a, b = sorted([r.source_record_id_l, r.source_record_id_r])
        if (a, b) in decided_keys or uf.find(a) == uf.find(b):
            continue
        if not uf.can_merge(uf.find(a), uf.find(b)):
            continue  # a constraint already rules this pair out
        queue.append((a, b, float(r.match_probability)))
    review = pd.DataFrame(queue, columns=["source_record_id_l", "source_record_id_r", "match_probability"])
    review = review.drop_duplicates(["source_record_id_l", "source_record_id_r"])
    return assign, review


def _mode(values):
    vals = [v for v in values if v is not None and not (isinstance(v, float) and pd.isna(v))]
    if not vals:
        return None
    return Counter(vals).most_common(1)[0][0]


def master_records(records: pd.DataFrame, assign: pd.DataFrame) -> pd.DataFrame:
    """The "best" record per person: latest phone, most complete name, a real DOB if any."""
    df = records.merge(assign, on="source_record_id")
    df = df.sort_values("record_date", na_position="first")
    out = []
    for nid, g in df.groupby("nirmaan_id", sort=False):
        given_key = _mode(g["given_key"])
        given = _mode(g.loc[g["given_key"] == given_key, "given_name"]) or _mode(g["given_name"])
        surname = _mode(g["surname"])
        initial = _mode(g["surname_initial"])
        dob = _mode(g["dob_std"])
        by = _mode(pd.to_numeric(g["birth_year"], errors="coerce").dropna().astype(int).tolist())
        phones = [p for p in g["phone_std"] if isinstance(p, str)]
        consents = set(g["consent_std"])
        programs = sorted(set(g["program"]) - {"registration"}, key=lambda p: ["school_adoption", "skilling", "impact_hiring"].index(p)
                          if p in ("school_adoption", "skilling", "impact_hiring") else 9)
        display = " ".join(w for w in [(given or "").title(),
                                         (surname or "").title() or ((initial or "").upper() + ".")] if w and w != ".")
        out.append({
            "nirmaan_id": nid,
            "display_name": display or "(no name)",
            "given_name": given, "surname": surname,
            "dob": dob, "birth_year": int(dob[:4]) if dob else by, "dob_verified": dob is not None,
            "gender": _mode(g["gender_std"]),
            "phone": phones[-1] if phones else None,
            "all_phones": ", ".join(dict.fromkeys(phones)),
            "guardian": _mode(g["guardian_given"]),
            "district_id": _mode(g["district_id"]),
            "village": _mode(g["village_std"]),
            "school_id": _mode(g["school_id"]),
            "consent_status": "no" if "no" in consents else ("yes" if consents == {"yes"} else "unknown"),
            "n_records": len(g),
            "programs": ",".join(programs),
            "n_programs": len(programs),
            "first_seen": g["record_date"].dropna().min(),
            "last_seen": g["record_date"].dropna().max(),
        })
    return pd.DataFrame(out)


def carry_forward_ids(assign: pd.DataFrame, previous: dict[str, str]) -> pd.DataFrame:
    """Keep each person's Nirmaan ID stable across rebuilds.

    Each new group inherits the previous ID that covers most of its rows (one to
    one, largest overlap first). So unlinking a row, or merging two groups, leaves
    the bigger part with the ID that referrals and bookmarks already point to.
    Groups that inherit nothing keep their hash ID, re-hashed if it is taken.
    """
    if not previous or assign.empty:
        return assign
    old = assign["source_record_id"].map(previous)
    counts = (assign.assign(old=old).dropna(subset=["old"])
              .groupby(["nirmaan_id", "old"]).size().reset_index(name="n")
              .sort_values(["n", "nirmaan_id", "old"], ascending=[False, True, True]))
    new_to_old: dict[str, str] = {}
    taken: set[str] = set()
    for r in counts.itertuples(index=False):
        if r.nirmaan_id in new_to_old or r.old in taken:
            continue
        new_to_old[r.nirmaan_id] = r.old
        taken.add(r.old)
    final: dict[str, str] = {}
    for nid, members in assign.groupby("nirmaan_id")["source_record_id"]:
        if nid in new_to_old:
            final[nid] = new_to_old[nid]
    for nid, members in assign.groupby("nirmaan_id")["source_record_id"]:
        if nid in final:
            continue
        cand = nid
        while cand in taken:
            cand = nirmaan_id([cand + "|" + min(members)])
        final[nid] = cand
        taken.add(cand)
    return assign.assign(nirmaan_id=assign["nirmaan_id"].map(final))
