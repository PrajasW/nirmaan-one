"""Read each program's sheet, map its headers to the standard fields, and standardise rows."""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import IO

import pandas as pd
import yaml
from rapidfuzz import fuzz

from pathways.config import CONFIG_DIR, settings
from pathways.standardise import standardise_row

PROGRAM_PREFIX = {"school_adoption": "SA", "skilling": "SD", "impact_hiring": "IH"}


@lru_cache(maxsize=1)
def column_config() -> dict:
    return yaml.safe_load((CONFIG_DIR / "column_maps.yaml").read_text())


def canonical_fields() -> list[str]:
    return list(column_config()["fields"])


def _norm_header(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/ ]", " ", str(h).lower())).strip()


def auto_map(headers: list[str]) -> dict[str, str | None]:
    """Map each sheet header to a standard field (or None). Exact alias first, then fuzzy."""
    fields = column_config()["fields"]
    alias_to_field = {_norm_header(a): f for f, aliases in fields.items() for a in aliases}
    mapping: dict[str, str | None] = {h: None for h in headers}
    taken: set[str] = set()
    # pass 1: exact alias match
    for h in headers:
        f = alias_to_field.get(_norm_header(h))
        if f and f not in taken:
            mapping[h] = f
            taken.add(f)
    # pass 2: fuzzy match for whatever is left
    for h in headers:
        if mapping[h]:
            continue
        nh = _norm_header(h)
        best = max(((fuzz.token_sort_ratio(nh, a), f) for a, f in alias_to_field.items()
                    if f not in taken), default=(0, None))
        if best[0] >= 88:
            mapping[h] = best[1]
            taken.add(best[1])
    return mapping


class SheetError(ValueError):
    """A sheet that cannot be read, worded for the person who uploaded it."""


def _unique_headers(cols) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for c in cols:
        c = str(c).strip() or "Unnamed"
        if c in seen:
            seen[c] += 1
            c = f"{c} ({seen[c]})"
        else:
            seen[c] = 1
        out.append(c)
    return out


def read_table(src: str | Path | IO, filename: str | None = None) -> pd.DataFrame:
    """Read xlsx or csv from a path or an uploaded file object; every cell as text."""
    name = str(filename or getattr(src, "name", None) or src)
    if hasattr(src, "getvalue"):
        data = src.getvalue()          # uploaded files: independent of the read position
    elif hasattr(src, "read"):
        data = src.read()
    else:
        data = Path(src).read_bytes()
    if not data or not data.strip():
        raise SheetError(f"{Path(name).name} is empty.")
    try:
        if name.lower().endswith((".csv", ".txt")):
            for enc in ("utf-8-sig", "cp1252"):   # Excel on Windows saves CSV as cp1252
                try:
                    text = data.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            # sep=None sniffs the delimiter (comma, semicolon, tab) from the file
            df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, sep=None, engine="python")
        else:
            df = pd.read_excel(io.BytesIO(data), dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError as e:
        raise SheetError(f"{Path(name).name} has no header row.") from e
    except (ValueError, KeyError, OSError) as e:
        raise SheetError(f"{Path(name).name} could not be read ({e}).") from e
    df.columns = _unique_headers(df.columns)
    return df


@dataclass
class SheetLoad:
    program: str
    source_sheet: str
    raw: pd.DataFrame
    mapping: dict[str, str | None]


def load_sheet(src, program: str, mapping: dict[str, str | None] | None = None,
               filename: str | None = None) -> SheetLoad:
    raw = read_table(src, filename)
    name = filename or getattr(src, "name", None) or Path(str(src)).name
    return SheetLoad(program, Path(str(name)).name, raw, mapping or auto_map(list(raw.columns)))


def to_source_records(load: SheetLoad, imported_at: dt.datetime | None = None) -> pd.DataFrame:
    """One standardised source_record row per sheet row. Raw values are kept untouched."""
    imported_at = imported_at or dt.datetime.now().replace(microsecond=0)
    fields = canonical_fields()
    prefix = PROGRAM_PREFIX.get(load.program, load.program[:2].upper())
    out = []
    for i, raw_row in enumerate(load.raw.to_dict("records")):
        row_ref = f"R{i + 2}"  # spreadsheet row number (row 1 is the header)
        canon = {f: None for f in fields}
        for col, f in load.mapping.items():
            if f and col in raw_row and canon.get(f) is None:   # first non-blank column wins
                v = raw_row[col]
                canon[f] = v if str(v).strip() != "" else None
        raw_text = json.dumps(raw_row, ensure_ascii=False, default=str, sort_keys=True)
        # The row's content is part of its ID, so review decisions and referrals can
        # only ever apply to the exact row they were made on, even if sheets change.
        content = hashlib.sha1(f"{load.program}|{raw_text}".encode()).hexdigest()[:6]
        out.append({
            "source_record_id": f"{prefix}-{row_ref}-{content}",
            "program": load.program,
            "source_sheet": load.source_sheet,
            "row_ref": row_ref,
            "imported_at": imported_at,
            **{f"f_{k}": (None if v is None else str(v)) for k, v in canon.items()},
            **standardise_row(load.program, canon),
            "raw_json": json.dumps(raw_row, ensure_ascii=False, default=str),
        })
    return pd.DataFrame(out)


def load_default_sheets() -> list[SheetLoad]:
    s = settings()
    loads = []
    for program, path in s.default_sheet_paths().items():
        if path.exists():
            loads.append(load_sheet(path, program))
    return loads


def ingest(loads: list[SheetLoad]) -> pd.DataFrame:
    frames = [to_source_records(l) for l in loads if len(l.raw)]
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    # Two sheets for the same program (or identical rows at the same position) would
    # otherwise share an ID; number the repeats so every row stays addressable.
    n = df.groupby("source_record_id").cumcount()
    df.loc[n > 0, "source_record_id"] = df.loc[n > 0, "source_record_id"] + "-" + (n[n > 0] + 1).astype(str)
    return df
