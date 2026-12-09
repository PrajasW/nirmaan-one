"""Probabilistic record linkage with Splink (Fellegi-Sunter model, DuckDB backend).

No single field has to agree. Each field comparison contributes a match weight
learned from the data, and the weights add up to a match probability per pair.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
import splink.comparison_level_library as cll
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from pathways.config import settings

log = logging.getLogger(__name__)

# Starter weights learned on the synthetic demo data; used only when a fresh install
# has too little data of its own to estimate a model.
DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "config" / "default_model.json"

# Columns handed to Splink. Everything else stays out of the model.
MATCH_COLUMNS = [
    "source_record_id", "program", "given_name", "surname", "surname_initial", "name_key",
    "given_key", "surname_key", "guardian_given", "gender_std", "dob_std", "birth_year",
    "phone_std", "phone_last8", "school_id", "district_id", "village_std", "pincode_std",
    "aadhaar4", "f_local_id",
]

# Friendly names for the review screen.
COMPARISON_LABELS = {
    "given_name": "Given name", "surname": "Surname", "guardian_given": "Father / guardian",
    "birth": "Date of birth / age", "gender_std": "Gender", "phone": "Phone",
    "school_id": "School", "place": "Village / district / pincode", "aadhaar4": "Aadhaar last 4",
    "f_local_id": "Program ID",
}


# Given names agree, allowing spelling variants, small typos and swapped order.
# "Kothapalli Priya" vs "Priya K": the name order is swapped and the initial lines up.
SWAPPED = ("((given_key_l = surname_key_r AND substr(given_name_r, 1, 1) = surname_initial_l)"
           " OR (surname_key_l = given_key_r AND substr(given_name_l, 1, 1) = surname_initial_r))")

# Gamma value Splink gives the "Different given name" level (the lowest non-null level).
GIVEN_DIFFERENT_GAMMA = 0


def comparisons() -> list:
    """One comparison per field. Where the data never shows a kind of disagreement for
    a true match (e.g. a different gender), EM would learn m = 0, so those levels
    carry a small fixed prior instead, which keeps them strongly negative."""
    given = cl.CustomComparison(
        output_column_name="given_name",
        comparison_description="Given name",
        comparison_levels=[
            cll.NullLevel("given_name"),
            cll.CustomLevel("name_key_l = name_key_r", "All name parts identical"),
            cll.ExactMatchLevel("given_name", term_frequency_adjustments=True),
            cll.ExactMatchLevel("given_key").configure(label_for_charts="Spelling variant (sounds the same)"),
            cll.JaroWinklerLevel("given_name", 0.88).configure(label_for_charts="Small typo"),
            cll.CustomLevel(SWAPPED, "Name order swapped"),
            # A person's given name almost never changes completely between records.
            cll.ElseLevel().configure(m_probability=0.01, fix_m_probability=True,
                                      label_for_charts="Different given name"),
        ],
    )
    surname = cl.CustomComparison(
        output_column_name="surname",
        comparison_description="Surname",
        comparison_levels=[
            cll.NullLevel("surname_initial"),
            cll.ExactMatchLevel("surname").configure(label_for_charts="Same surname"),
            cll.Or(cll.ExactMatchLevel("surname_key"), cll.JaroWinklerLevel("surname", 0.88)
                   ).configure(label_for_charts="Surname spelling variant"),
            cll.ExactMatchLevel("surname_initial").configure(label_for_charts="Same surname initial"),
            cll.ElseLevel().configure(label_for_charts="Different surname"),
        ],
    )
    guardian = cl.CustomComparison(
        output_column_name="guardian_given",
        comparison_description="Father / guardian name",
        comparison_levels=[
            cll.NullLevel("guardian_given"),
            cll.JaroWinklerLevel("guardian_given", 0.92).configure(label_for_charts="Same father / guardian"),
            cll.JaroWinklerLevel("guardian_given", 0.80).configure(label_for_charts="Similar father / guardian"),
            cll.ElseLevel().configure(label_for_charts="Different father / guardian"),
        ],
    )
    birth = cl.CustomComparison(
        output_column_name="birth",
        comparison_description="Date of birth or age",
        comparison_levels=[
            cll.NullLevel("birth_year"),
            cll.ExactMatchLevel("dob_std").configure(label_for_charts="Same date of birth"),
            cll.ExactMatchLevel("birth_year").configure(label_for_charts="Same birth year"),
            cll.AbsoluteDifferenceLevel("birth_year", 1).configure(label_for_charts="Birth year within 1"),
            cll.AbsoluteDifferenceLevel("birth_year", 2).configure(label_for_charts="Birth year within 2"),
            # Ages are often estimated, but a gap of 3+ years in one person is rare.
            cll.ElseLevel().configure(m_probability=0.01, fix_m_probability=True,
                                      label_for_charts="Birth years far apart"),
        ],
    )
    gender = cl.CustomComparison(
        output_column_name="gender_std",
        comparison_description="Gender",
        comparison_levels=[
            cll.NullLevel("gender_std"),
            cll.ExactMatchLevel("gender_std").configure(label_for_charts="Same gender"),
            cll.ElseLevel().configure(m_probability=0.01, fix_m_probability=True,
                                      label_for_charts="Different gender"),
        ],
    )
    phone = cl.CustomComparison(
        output_column_name="phone",
        comparison_description="Phone",
        comparison_levels=[
            cll.NullLevel("phone_std"),
            # term-frequency adjusted: a number shared by a whole family counts for less
            cll.ExactMatchLevel("phone_std", term_frequency_adjustments=True).configure(
                label_for_charts="Same phone"),
            cll.ExactMatchLevel("phone_last8").configure(
                label_for_charts="Last 8 digits match", m_probability=0.01, fix_m_probability=True,
                u_probability=1e-4, fix_u_probability=True),
            cll.ElseLevel().configure(label_for_charts="Different phone"),
        ],
    )
    school = cl.CustomComparison(
        output_column_name="school_id",
        comparison_description="School",
        comparison_levels=[
            cll.NullLevel("school_id"),
            cll.ExactMatchLevel("school_id").configure(label_for_charts="Same school"),
            cll.ElseLevel().configure(label_for_charts="Different school"),
        ],
    )
    place = cl.CustomComparison(
        output_column_name="place",
        comparison_description="Village / district / pincode",
        comparison_levels=[
            cll.NullLevel("district_id"),
            cll.And(cll.ExactMatchLevel("district_id"),
                    cll.Or(cll.ExactMatchLevel("pincode_std"), cll.ExactMatchLevel("village_std"))
                    ).configure(label_for_charts="Same village or pincode"),
            cll.ExactMatchLevel("district_id").configure(label_for_charts="Same district"),
            cll.ElseLevel().configure(label_for_charts="Different district"),
        ],
    )
    aadhaar = cl.CustomComparison(
        output_column_name="aadhaar4",
        comparison_description="Aadhaar last 4 digits",
        comparison_levels=[
            cll.NullLevel("aadhaar4"),
            cll.ExactMatchLevel("aadhaar4").configure(label_for_charts="Same Aadhaar last 4"),
            cll.ElseLevel().configure(m_probability=0.01, fix_m_probability=True,
                                      label_for_charts="Different Aadhaar last 4"),
        ],
    )
    local_id = cl.CustomComparison(
        output_column_name="f_local_id",
        comparison_description="Program's own ID (e.g. admission number)",
        comparison_levels=[
            cll.NullLevel("f_local_id"),
            cll.ExactMatchLevel("f_local_id").configure(label_for_charts="Same program ID"),
            # A school keeps one admission number per student, so two different
            # numbers in the same school register point to two different students.
            cll.CustomLevel("program_l = 'school_adoption' AND program_r = 'school_adoption' "
                            "AND school_id_l = school_id_r",
                            "Different admission no. in the same school",
                            ).configure(m_probability=0.005, fix_m_probability=True),
            cll.ElseLevel().configure(label_for_charts="Different programs' IDs (not informative)"),
        ],
    )
    return [given, surname, guardian, birth, gender, phone, school, place, aadhaar, local_id]


def blocking_rules() -> list:
    """Only compare plausible candidates instead of every row against every row."""
    return [
        block_on("phone_std"),
        block_on("phone_last8"),
        block_on("aadhaar4"),
        block_on("district_id", "given_key"),
        block_on("school_id", "birth_year"),
        block_on("given_key", "birth_year"),
        block_on("name_key"),
    ]


def build_settings() -> SettingsCreator:
    return SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="source_record_id",
        comparisons=comparisons(),
        blocking_rules_to_generate_predictions=blocking_rules(),
        retain_intermediate_calculation_columns=True,
        retain_matching_columns=True,
    )


def match_input(records: pd.DataFrame) -> pd.DataFrame:
    """Rows that may be linked: everyone except those who declined data sharing."""
    df = records[records["consent_std"] != "no"][MATCH_COLUMNS].copy()
    df["birth_year"] = pd.to_numeric(df["birth_year"], errors="coerce").astype("Int64")
    return df


def _linker(df: pd.DataFrame, model: SettingsCreator | dict | Path | str) -> Linker:
    db_api = DuckDBAPI()
    sdf = db_api.register(df, dataset_display_name="beneficiaries")
    return Linker(sdf, model, log_level=logging.WARNING)


def train(df: pd.DataFrame, labels: pd.DataFrame | None = None, seed: int = 42) -> Linker:
    """Estimate the model from the data itself (no labels needed).

    If reviewers have confirmed enough matching pairs, those are used to seed the
    m probabilities before EM refines them: the "learn" step.
    """
    linker = _linker(df, build_settings())
    t = linker.training
    t.estimate_probability_two_random_records_match(
        [block_on("phone_std", "given_name"), block_on("aadhaar4", "given_name"),
         "l.name_key = r.name_key and l.birth_year = r.birth_year and l.district_id = r.district_id"],
        recall=0.6,
    )
    t.estimate_u_using_random_sampling(max_pairs=3e6, seed=seed)
    if labels is not None and len(labels):
        lab = labels.copy()
        lab["source_dataset_l"] = "beneficiaries"
        lab["source_dataset_r"] = "beneficiaries"
        lab = lab[["source_dataset_l", "source_record_id_l", "source_dataset_r", "source_record_id_r"]]
        linker.table_management.register_table(lab, "reviewer_labels", overwrite=True)
        t.estimate_m_from_pairwise_labels("reviewer_labels")
        # A few dozen labels leave some levels unobserved (m = 0); floor them before EM.
        linker = regularise(linker, df)
        t = linker.training
    # Each EM session cannot learn the fields it blocks on, so two sessions with
    # different blocks cover every comparison between them.
    # Splink cannot learn a comparison from a session whose blocking rule uses one of
    # its columns, so two sessions with different blocks cover every comparison.
    # Neither blocks on phone: phone blocks are dominated by siblings. Neither blocks
    # on a surname column either, because the given-name comparison reads them.
    t.estimate_parameters_using_expectation_maximisation(block_on("given_key", "birth_year"))
    t.estimate_parameters_using_expectation_maximisation(block_on("district_id", "gender_std"))
    return regularise(linker, df)


M_FLOOR = 0.01


def regularise(linker: Linker, df: pd.DataFrame) -> Linker:
    """Floor every learned m probability at M_FLOOR.

    On clean-ish data EM can learn that true matches *never* disagree on, say,
    school, giving that level a weight of -250 so one typo vetoes a match. Real
    sheets have such typos, so no single disagreement is allowed to be a veto.
    """
    model = linker.misc.save_model_to_json()
    for comp in model["comparisons"]:
        for lv in comp["comparison_levels"]:
            if lv.get("is_null_level"):
                continue
            m = lv.get("m_probability")
            if m is None or m < M_FLOOR:
                lv["m_probability"] = M_FLOOR
    return _linker(df, model)


def save_model(linker: Linker, path: Path | None = None) -> Path:
    path = Path(path or settings().model_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    linker.misc.save_model_to_json(str(path), overwrite=True)
    return path


# Below this many rows, "how common is this value" can't be measured from the data:
# in a 3-row upload a shared phone looks like it belongs to 2/3 of everyone.
TF_MIN_ROWS = 200


def load_linker(df: pd.DataFrame, path: Path | None = None) -> Linker:
    model = json.loads(Path(path or settings().model_path).read_text())
    if len(df) < TF_MIN_ROWS:
        for comp in model["comparisons"]:
            for lv in comp["comparison_levels"]:
                # (a weight of 0 is read back as the default 1.0, so drop the adjustment)
                lv.pop("tf_adjustment_column", None)
                lv.pop("tf_adjustment_weight", None)
    return _linker(df, model)


def predict(linker: Linker, floor: float) -> pd.DataFrame:
    pred = linker.inference.predict(threshold_match_probability=floor).as_pandas_dataframe()
    return pred.sort_values("match_probability", ascending=False).reset_index(drop=True)


def run_matching(records: pd.DataFrame, retrain: bool = False, labels: pd.DataFrame | None = None,
                 model_path: Path | None = None, floor: float | None = None) -> tuple[pd.DataFrame, dict]:
    """Return scored candidate pairs and a short description of the model used."""
    s = settings()
    model_path = Path(model_path or s.model_path)
    df = match_input(records)
    trained = False
    fallback = None
    if retrain or not model_path.exists():
        try:
            linker = train(df, labels=labels)
            save_model(linker, model_path)
            trained = True
        except Exception as e:  # too little data for EM to estimate the weights
            # Fall back to the last saved model, else the bundled starter model
            # (trained on the synthetic demo data), so small uploads still link.
            use = model_path if model_path.exists() else DEFAULT_MODEL
            if not use.exists():
                raise
            fallback = (f"there were too few rows ({len(df)}) to re-estimate the match model "
                        f"({type(e).__name__}); used the {'saved' if use == model_path else 'starter'} model instead")
            log.warning(fallback)
            linker = load_linker(df, use)
    else:
        linker = load_linker(df, model_path)
    pred = predict(linker, s.predict_floor if floor is None else floor)
    info = {"trained": trained, "model_path": str(model_path), "pairs_scored": int(len(pred)),
            "records_in_model": int(len(df)),
            "labels_used": int(len(labels)) if labels is not None and trained else 0,
            "fallback": fallback}
    return pred, info


def level_labels(model_path: Path | None = None) -> dict[str, dict[int, str]]:
    """comparison name -> {gamma value -> human label}, read from the saved model."""
    m = json.loads(Path(model_path or settings().model_path).read_text())
    out: dict[str, dict[int, str]] = {}
    for c in m["comparisons"]:
        name = c["output_column_name"]
        out[name] = {}
        levels = [lv for lv in c["comparison_levels"] if not lv.get("is_null_level")]
        n = len(levels)
        for i, lv in enumerate(levels):
            out[name][n - 1 - i] = lv.get("label_for_charts") or lv["sql_condition"]
        out[name][-1] = "Missing on one side"
    return out
