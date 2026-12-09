"""Score the linkage against the synthetic answer key (pairwise precision / recall)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_truth(answer_key: Path, records: pd.DataFrame) -> pd.Series | None:
    """source_record_id -> true person, or None if the key doesn't fit the loaded sheets."""
    if not Path(answer_key).exists():
        return None
    key = pd.read_csv(answer_key)
    full = records
    # rows registered in the app are not part of the demo sheets the key describes
    records = records[records["program"].isin(set(key["program"]))]
    loaded = records.groupby("program").size().to_dict()
    expected = key.groupby("program").size().to_dict()
    if loaded != expected:
        return None
    # The key describes the generated demo files only; an upload with the same row
    # counts is a different dataset.
    from pathways.config import settings
    demo_files = {p: cfg["file"] for p, cfg in settings().programs.items()}
    sheets = records.groupby("program")["source_sheet"].first().to_dict()
    if any(demo_files.get(p) != f for p, f in sheets.items()):
        return None
    by_row = dict(zip(zip(key["program"], key["row_ref"]), key["true_person_id"]))
    truth = [by_row.get((p, r)) for p, r in zip(full["program"], full["row_ref"])]
    return pd.Series(truth, index=full["source_record_id"].values, name="true_person_id")


def _pairs(sizes) -> int:
    return int(sum(n * (n - 1) // 2 for n in sizes))


def evaluate(records: pd.DataFrame, assign: pd.DataFrame, answer_key: Path) -> dict | None:
    truth = load_truth(answer_key, records)
    if truth is None:
        return None
    eligible = records.loc[records["consent_std"] != "no", "source_record_id"]
    df = assign[assign["source_record_id"].isin(eligible)].copy()
    df["truth"] = df["source_record_id"].map(truth)
    df = df[df["truth"].notna()]
    tp = _pairs(df.groupby(["nirmaan_id", "truth"]).size())
    pred_pairs = _pairs(df.groupby("nirmaan_id").size())
    true_pairs = _pairs(df.groupby("truth").size())
    precision = tp / pred_pairs if pred_pairs else 1.0
    recall = tp / true_pairs if true_pairs else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    per_pred = df.groupby("nirmaan_id")["truth"].nunique()
    per_true = df.groupby("truth")["nirmaan_id"].nunique()
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "true_people": int(df["truth"].nunique()),
        "predicted_people": int(df["nirmaan_id"].nunique()),
        "over_merged_ids": int((per_pred > 1).sum()),   # one ID holding two real people
        "split_people": int((per_true > 1).sum()),      # one person spread over two IDs
        "rows_evaluated": int(len(df)),
        "opted_out_rows": int(((records["consent_std"] == "no") & truth.reindex(records["source_record_id"]).notna().values).sum()),
    }
