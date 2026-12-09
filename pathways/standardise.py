"""Clean every row the same way so that rows from different sheets can be compared.

Names lose titles and punctuation and are split into given name, surname and
initial. Phones become 10 digits. Dates of birth become ISO dates, or a birth year
estimated from age. School and district names are mapped to the master lists.
"""
from __future__ import annotations

import datetime as dt
import re
from functools import lru_cache

import pandas as pd
from dateutil import parser as dparser
from rapidfuzz import fuzz, process

from pathways.config import settings

TITLES = {"mr", "mrs", "ms", "miss", "kumari", "ku", "kum", "smt", "shri", "master", "dr", "km"}
# Common abbreviations that people write interchangeably.
CANONICAL_TOKENS = {"mohd": "mohammed", "md": "mohammed", "muhammad": "mohammed",
                    "mohammad": "mohammed", "sk": "shaik", "shaikh": "shaik", "sheikh": "shaik"}

DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %b %Y", "%d-%b-%Y",
                "%d/%m/%y", "%d-%m-%y", "%Y/%m/%d"]


# ---------------------------------------------------------------- masters
@lru_cache(maxsize=1)
def surname_list() -> tuple[str, ...]:
    return tuple(pd.read_csv(settings().masters_dir / "surnames.csv")["surname"].str.lower())


@lru_cache(maxsize=1)
def _district_lookup() -> dict[str, str]:
    df = pd.read_csv(settings().masters_dir / "districts.csv")
    out = {}
    for _, r in df.iterrows():
        out[_norm_place(r.district)] = r.district_id
        for a in str(r.aliases).split("|"):
            out[_norm_place(a)] = r.district_id
    return out


@lru_cache(maxsize=1)
def _school_lookup() -> dict[str, str]:
    df = pd.read_csv(settings().masters_dir / "schools.csv")
    out = {}
    for _, r in df.iterrows():
        out[_norm_place(r.school)] = r.school_id
        for a in str(r.aliases).split("|"):
            out[_norm_place(a)] = r.school_id
    return out


def _norm_place(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    return re.sub(r"\s+", " ", s).strip()


def _map_master(value, lookup: dict[str, str], cutoff: int) -> str | None:
    if _blank(value):
        return None
    key = _norm_place(value)
    if key in lookup:
        return lookup[key]
    hit = process.extractOne(key, list(lookup), scorer=fuzz.token_sort_ratio, score_cutoff=cutoff)
    return lookup[hit[0]] if hit else None


def district_id(value) -> str | None:
    return _map_master(value, _district_lookup(), 80)


def school_id(value) -> str | None:
    return _map_master(value, _school_lookup(), 85)


# ---------------------------------------------------------------- helpers
def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and pd.isna(v):
        return True
    return str(v).strip().lower() in {"", "nan", "none", "na", "n/a", "-", "nat"}


def clean_text(v) -> str | None:
    if _blank(v):
        return None
    return re.sub(r"\s+", " ", str(v)).strip()


def name_tokens(text) -> list[str]:
    if _blank(text):
        return []
    s = str(text).lower()
    s = re.sub(r"[^a-z ]", " ", s)
    toks = [t for t in s.split() if t not in TITLES]
    toks = [CANONICAL_TOKENS.get(t, t) for t in toks]
    # "sai kumar" -> "saikumar": compound given names are written both ways
    merged: list[str] = []
    for t in toks:
        if t == "kumar" and merged and len(merged[-1]) > 1:
            merged[-1] = merged[-1] + t
        else:
            merged.append(t)
    return merged


# Indian names are transliterated many ways (Lakshmi/Laxmi, Sowmya/Soumya,
# Prashanth/Prasant). This key folds the usual alternatives together.
_INDIC_RULES = [("ksh", "x"), ("ow", "u"), ("au", "u"), ("ou", "u"), ("ee", "i"), ("oo", "u"),
                ("aa", "a"), ("w", "v"), ("z", "j"), ("q", "k"), ("ph", "f")]


def indic_key(name: str | None) -> str | None:
    if not name:
        return None
    s = name.lower()
    for a, b in _INDIC_RULES:
        s = s.replace(a, b)
    s = re.sub(r"([bcdfgjklmnpqrstvxy])h", r"\1", s)   # aspirates: th->t, sh->s, dh->d
    s = re.sub(r"(.)\1+", r"\1", s)                    # doubled letters
    s = s.replace("y", "i") if len(s) > 3 else s
    s = re.sub(r"a$", "", s) if len(s) > 4 else s      # srinivasa -> srinivas
    return s or None


def _surname_score(tok: str) -> float:
    if len(tok) < 2:
        return 0.0
    hit = process.extractOne(tok, surname_list(), scorer=fuzz.ratio)
    return hit[1] if hit else 0.0


def parse_name(full=None, first=None, last=None) -> dict:
    """Return given name, surname, surname initial and the sorted full-token key."""
    if not _blank(first) or not _blank(last):
        ft, lt = name_tokens(first), name_tokens(last)
        # first/last columns swapped by the data-entry operator?
        if ft and lt and len(lt[0]) > 1 and _surname_score(ft[0]) >= 90 > _surname_score(lt[0]):
            ft, lt = lt, ft
        full_tokens = [t for t in ft + lt if len(t) > 1]
        given = next((t for t in ft if len(t) > 1), None)
        surname = next((t for t in lt if len(t) > 1), None)
        initial = (surname or (lt[0] if lt else "") or "")[:1] or None
        if given is None and surname:
            given, surname = surname, None
        return _name_out(given, surname, initial, full_tokens)

    toks = name_tokens(full)
    full_tokens = [t for t in toks if len(t) > 1]
    initials = [t for t in toks if len(t) == 1]
    given = surname = None
    if len(full_tokens) == 1:
        given = full_tokens[0]
    elif len(full_tokens) >= 2:
        scores = [_surname_score(t) for t in full_tokens]
        best = max(range(len(full_tokens)), key=lambda i: scores[i])
        if scores[best] >= 80:
            surname = full_tokens[best]
            rest = [t for i, t in enumerate(full_tokens) if i != best]
            given = rest[0]
        else:
            given, surname = full_tokens[0], full_tokens[-1]
    initial = surname[0] if surname else (initials[0] if initials else None)
    return _name_out(given, surname, initial, full_tokens)


def _name_out(given, surname, initial, full_tokens) -> dict:
    return {
        "given_name": given,
        "surname": surname,
        "surname_initial": initial,
        "name_key": " ".join(sorted(full_tokens)) or None,
        "given_key": indic_key(given),
        "surname_key": indic_key(surname),
    }


def guardian_given(text, own_surname: str | None = None) -> str | None:
    toks = [t for t in name_tokens(text) if len(t) > 1]
    if own_surname:
        toks = [t for t in toks if fuzz.ratio(t, own_surname) < 85] or toks
    toks = [t for t in toks if _surname_score(t) < 90] or toks
    return toks[0] if toks else None


def phone10(v) -> str | None:
    if _blank(v):
        return None
    d = re.sub(r"\D", "", str(v).split(".")[0] if re.fullmatch(r"\d+\.0", str(v)) else str(v))
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return d if len(d) == 10 and d[0] in "6789" else None


def parse_date(v) -> dt.date | None:
    if _blank(v):
        return None
    if isinstance(v, (dt.datetime, pd.Timestamp)):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} 00:00:00", s):
        s = s[:10]
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    try:
        return dparser.parse(s, dayfirst=True).date()
    except (ValueError, OverflowError):
        return None


def gender(v) -> str | None:
    if _blank(v):
        return None
    s = str(v).strip().lower()
    if s in {"m", "male", "boy", "man"}:
        return "M"
    if s in {"f", "female", "girl", "woman"}:
        return "F"
    return None


def digits(v, n: int) -> str | None:
    if _blank(v):
        return None
    d = re.sub(r"\D", "", str(v).split(".")[0])
    return d[-n:] if len(d) >= n else None


def consent(v) -> str:
    if _blank(v):
        return "unknown"
    s = str(v).strip().lower()
    if s in {"y", "yes", "1", "true"}:
        return "yes"
    if s in {"n", "no", "0", "false"}:
        return "no"
    return "unknown"


def to_int(v) -> int | None:
    if _blank(v):
        return None
    m = re.search(r"\d+", str(v))
    return int(m.group()) if m else None


ROMAN = {"vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12}


def school_class(v) -> int | None:
    """'10', '10.0', 'X', 'Class 10', 'Std-10', '10th', 'Class XII' -> int (1-12)."""
    if _blank(v):
        return None
    s = str(v).strip().lower()
    m = re.search(r"\d+", s)
    if m:
        n = int(m.group())
        return n if 1 <= n <= 12 else None
    for tok in re.findall(r"[a-z]+", s):
        if tok in ROMAN:
            return ROMAN[tok]
    return None


def academic_year_start(v) -> int | None:
    if _blank(v):
        return None
    m = re.search(r"(20\d{2})", str(v))
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- row level
def record_date(program: str, row: dict) -> dt.date | None:
    """The date a row describes, used to turn an age into a birth year and to order events."""
    if program == "school_adoption":
        y = academic_year_start(row.get("academic_year"))
        return dt.date(y, 6, 1) if y else None
    if program == "skilling":
        return parse_date(row.get("start_date"))
    if program == "impact_hiring":
        return parse_date(row.get("joining_date"))
    return parse_date(row.get("start_date") or row.get("joining_date"))


def standardise_row(program: str, row: dict) -> dict:
    name = parse_name(row.get("full_name"), row.get("first_name"), row.get("last_name"))
    rdate = record_date(program, row)
    dob = parse_date(row.get("dob"))
    if dob and (dob.year < 1950 or (rdate and dob > rdate) or dob > settings().as_of):
        dob = None
    age = to_int(row.get("age"))
    birth_year = dob.year if dob else (rdate.year - age if (age and rdate and 5 <= age <= 80) else None)
    if birth_year is None and program == "school_adoption":
        # a Class 10 student in the 2023-24 year was born around 2008
        cls, ay = school_class(row.get("class")), academic_year_start(row.get("academic_year"))
        if cls and ay:
            birth_year = ay - cls - 5
    ph = phone10(row.get("phone"))
    sch = school_id(row.get("school"))
    dist = district_id(row.get("district"))
    return {
        **name,
        "guardian_given": guardian_given(row.get("guardian_name"), name["surname"]),
        "gender_std": gender(row.get("gender")),
        "dob_std": dob.isoformat() if dob else None,
        "birth_year": birth_year,
        "dob_estimated": dob is None and birth_year is not None,
        "phone_std": ph,
        "phone_last8": ph[-8:] if ph else None,
        "school_id": sch,
        "district_id": dist,
        "village_std": (clean_text(row.get("village")) or "").lower() or None,
        "pincode_std": digits(row.get("pincode"), 6),
        "aadhaar4": digits(row.get("aadhaar_last4"), 4),
        "consent_std": consent(row.get("consent")),
        "record_date": rdate.isoformat() if rdate else None,
    }
