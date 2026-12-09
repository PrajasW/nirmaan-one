"""Find a person by name (fuzzy, any spelling seen in any sheet) or by phone."""
from __future__ import annotations

import re

import pandas as pd
from rapidfuzz import fuzz

from pathways.standardise import indic_key, name_tokens


def search_people(query: str, people: pd.DataFrame, records: pd.DataFrame, limit: int = 15) -> pd.DataFrame:
    """people: person table; records: source_record joined with link (needs nirmaan_id)."""
    query = (query or "").strip()
    if not query:
        return people.head(0)
    digits = re.sub(r"\D", "", query)
    if len(digits) >= 4 and len(digits) >= len(query.replace(" ", "")) - 3:
        hit = records[records["phone_std"].fillna("").str.contains(digits[-10:], regex=False)]
        ids = hit["nirmaan_id"].unique()
        out = people[people["nirmaan_id"].isin(ids)].copy()
        out["score"] = 100
        return out.head(limit)

    q_tokens = [t for t in name_tokens(query) if len(t) > 1]
    if not q_tokens:
        return people.head(0)
    q_keys = [indic_key(t) for t in q_tokens]
    scores: dict[str, float] = {}
    for nid, g, s in zip(records["nirmaan_id"], records["given_name"].fillna(""), records["surname"].fillna("")):
        cand = [t for t in (g, s) if t]
        if not cand:
            continue
        best = 0.0
        for qt, qk in zip(q_tokens, q_keys):
            tok_best = max(max(fuzz.ratio(qt, c), 100.0 if indic_key(c) == qk else 0.0) for c in cand)
            best += tok_best
        score = best / len(q_tokens)
        if score > scores.get(nid, 0):
            scores[nid] = score
    ranked = pd.Series(scores, name="score")
    ranked = ranked[ranked >= 75].sort_values(ascending=False)
    out = people.set_index("nirmaan_id").join(ranked, how="inner").reset_index()
    return out.sort_values(["score", "n_programs", "n_records"], ascending=False).head(limit)
