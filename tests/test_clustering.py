import pandas as pd

from pathways.clustering import cluster, exclusive_keys, nirmaan_id

EMPTY = pd.DataFrame(columns=["source_record_id_l", "source_record_id_r", "decision"])


def pred(rows):
    return pd.DataFrame(rows, columns=["source_record_id_l", "source_record_id_r", "match_probability",
                                       "gamma_given_name"])


def groups(assign):
    return sorted(sorted(g) for g in assign.groupby("nirmaan_id")["source_record_id"].apply(list))


def test_auto_links_and_review_band():
    p = pred([("A", "B", 0.99, 5), ("B", "C", 0.7, 5), ("D", "E", 0.2, 5)])
    assign, review = cluster(list("ABCDE"), p, EMPTY, auto_link=0.95, review_floor=0.5)
    assert groups(assign) == [["A", "B"], ["C"], ["D"], ["E"]]
    assert list(zip(review.source_record_id_l, review.source_record_id_r)) == [("B", "C")]


def test_different_given_name_never_auto_links():
    p = pred([("A", "B", 0.999, 0)])  # gamma 0 = "Different given name": likely a sibling
    assign, review = cluster(list("AB"), p, EMPTY, auto_link=0.95, review_floor=0.5)
    assert groups(assign) == [["A"], ["B"]]
    assert len(review) == 1


def test_cannot_link_blocks_transitive_merge():
    p = pred([("A", "B", 0.99, 5), ("B", "C", 0.98, 5)])
    decisions = pd.DataFrame([("A", "C", "different")], columns=["source_record_id_l", "source_record_id_r", "decision"])
    assign, _ = cluster(list("ABC"), p, decisions, auto_link=0.95, review_floor=0.5)
    assert groups(assign) == [["A", "B"], ["C"]]


def test_reviewer_same_links_below_threshold():
    p = pred([("A", "B", 0.6, 5)])
    decisions = pd.DataFrame([("A", "B", "same")], columns=["source_record_id_l", "source_record_id_r", "decision"])
    assign, review = cluster(list("AB"), p, decisions, auto_link=0.95, review_floor=0.5)
    assert groups(assign) == [["A", "B"]]
    assert set(assign["method"]) == {"reviewed"}
    assert review.empty


def test_admission_numbers_are_exclusive():
    recs = pd.DataFrame({
        "source_record_id": ["A", "B", "C"],
        "program": ["school_adoption"] * 3,
        "school_id": ["SCH07"] * 3,
        "f_local_id": ["SCH07/22/590", "SCH07/23/218", "SCH07/22/590"],
    })
    p = pred([("A", "B", 0.999, 5), ("A", "C", 0.999, 5), ("B", "C", 0.999, 5)])
    assign, _ = cluster(list("ABC"), p, EMPTY, 0.95, 0.5, exclusive=exclusive_keys(recs))
    assert groups(assign) == [["A", "C"], ["B"]]


def test_nirmaan_id_is_stable():
    assert nirmaan_id(["SD-R5", "SA-R10"]) == nirmaan_id(["SA-R10", "SD-R5", "IH-R99"][:2])
    assert nirmaan_id(["SA-R10"]).startswith("NRM-")
