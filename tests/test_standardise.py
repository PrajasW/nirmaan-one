import datetime as dt

import pytest

from pathways import standardise as S


@pytest.mark.parametrize("raw,expected", [
    ("9876543210", "9876543210"),
    ("+91 98765 43210", "9876543210"),
    ("+919876543210", "9876543210"),
    ("098765 43210", "9876543210"),
    ("98765-43210", "9876543210"),
    ("9876543210.0", "9876543210"),
    ("12345", None),
    ("5876543210", None),   # Indian mobiles start 6-9
    ("", None),
    (None, None),
])
def test_phone10(raw, expected):
    assert S.phone10(raw) == expected


def test_name_surname_first_with_title():
    n = S.parse_name("Kumari KOTHAPALLI PRIYA")
    assert (n["given_name"], n["surname"], n["surname_initial"]) == ("priya", "kothapalli", "k")


def test_name_initial_only():
    n = S.parse_name("Priya K.")
    assert n["given_name"] == "priya" and n["surname"] is None and n["surname_initial"] == "k"
    assert S.parse_name("K. Priya")["given_name"] == "priya"


def test_name_split_columns_swapped():
    n = S.parse_name(first="Pittala", last="Pavani")
    assert (n["given_name"], n["surname"]) == ("pavani", "pittala")


def test_name_compound_and_abbreviation():
    assert S.parse_name("Sai Kumar Reddy")["given_name"] == "saikumar"
    assert S.parse_name("Irfan Mohd")["surname"] == "mohammed"


@pytest.mark.parametrize("a,b", [("lakshmi", "laxmi"), ("shrinivas", "srinivas"), ("sowmya", "saumya"),
                                 ("keerthi", "kirti"), ("prashanth", "prashant"), ("mownika", "mounika")])
def test_indic_key_folds_spelling_variants(a, b):
    assert S.indic_key(a) == S.indic_key(b)


@pytest.mark.parametrize("a,b", [("irfan", "imran"), ("ravi", "kiran"), ("divya", "kavya")])
def test_indic_key_keeps_different_names_apart(a, b):
    assert S.indic_key(a) != S.indic_key(b)


@pytest.mark.parametrize("raw", ["14/03/2006", "14-03-2006", "2006-03-14", "14.03.2006", "14 Mar 2006", "14/03/06"])
def test_parse_date_formats(raw):
    assert S.parse_date(raw) == dt.date(2006, 3, 14)


def test_birth_year_from_age_and_from_class():
    row = {"age": "19", "start_date": "08-07-2024"}
    assert S.standardise_row("skilling", row)["birth_year"] == 2005
    sa = {"class": "X", "academic_year": "2021-22"}
    out = S.standardise_row("school_adoption", sa)
    assert out["birth_year"] == 2006 and out["dob_estimated"]


def test_dob_after_record_date_is_rejected():
    out = S.standardise_row("skilling", {"dob": "01/01/2030", "start_date": "01-01-2024"})
    assert out["dob_std"] is None


def test_masters_and_flags():
    assert S.district_id("R R Dist") == "RRD"
    assert S.district_id("Medchal") == "MDL"
    assert S.school_id("Z.P.H.S. GANDIPET") == "SCH02"
    assert S.school_id("Some Private School") is None
    assert S.gender("Girl") == "F" and S.gender("boy") == "M"
    assert S.consent("Y") == "yes" and S.consent("") == "unknown" and S.consent("N") == "no"
    assert S.digits("XXXX XXXX 1234", 4) == "1234"
