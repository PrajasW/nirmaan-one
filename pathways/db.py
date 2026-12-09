"""DuckDB storage for the registry.

Rebuilt on every pipeline run: source_record, person, link, journey_event, rule,
match_candidate. Kept across runs, because people made them: match_review
decisions, referral status/owner/notes, registrations, programmes and
enrolments made in the app, and the audit_log.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from contextlib import contextmanager
from pathlib import Path

import duckdb
import pandas as pd

from pathways.config import settings

PERSISTENT_DDL = [
    """CREATE TABLE IF NOT EXISTS match_review (
        pair_key VARCHAR PRIMARY KEY,
        source_record_id_l VARCHAR, source_record_id_r VARCHAR,
        match_probability DOUBLE,
        decision VARCHAR,          -- NULL (pending), 'same', 'different'
        method VARCHAR,            -- 'review' or 'unlink'
        reviewed_by VARCHAR, reviewed_at TIMESTAMP, queued_at TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS referral (
        referral_id VARCHAR PRIMARY KEY,
        nirmaan_id VARCHAR, rule_id VARCHAR, reason VARCHAR, owner_team VARCHAR,
        assigned_to VARCHAR, status VARCHAR, due_date DATE,
        created_at TIMESTAMP, updated_at TIMESTAMP, closed_at TIMESTAMP,
        notes VARCHAR, active BOOLEAN)""",
    """CREATE TABLE IF NOT EXISTS audit_log (
        ts TIMESTAMP, actor VARCHAR, action VARCHAR, entity VARCHAR,
        entity_id VARCHAR, details VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS run_log (
        run_id VARCHAR, ts TIMESTAMP, metrics VARCHAR)""",
    # Nirmaan One: people registered directly in the app (each becomes a source row)
    """CREATE TABLE IF NOT EXISTS registration (
        reg_id VARCHAR PRIMARY KEY,
        full_name VARCHAR, gender VARCHAR, dob VARCHAR, age VARCHAR, phone VARCHAR,
        guardian_name VARCHAR, village VARCHAR, district VARCHAR, pincode VARCHAR,
        aadhaar_last4 VARCHAR, consent VARCHAR, notes VARCHAR,
        linked_to VARCHAR,          -- Nirmaan ID chosen at registration, if any
        registered_by VARCHAR, registered_at TIMESTAMP)""",
    # Nirmaan One: programmes created and run in the app
    """CREATE TABLE IF NOT EXISTS programme (
        programme_id VARCHAR PRIMARY KEY,
        name VARCHAR, program VARCHAR, district_id VARCHAR, centre VARCHAR,
        start_date DATE, end_date DATE, capacity INTEGER, description VARCHAR,
        status VARCHAR, created_by VARCHAR, created_at TIMESTAMP)""",
    # enrolment of a person in a programme; anchor_record_id finds the person again after merges
    """CREATE TABLE IF NOT EXISTS enrollment (
        enrollment_id VARCHAR PRIMARY KEY,
        programme_id VARCHAR, nirmaan_id VARCHAR, anchor_record_id VARCHAR,
        enrolled_on DATE, status VARCHAR, progress INTEGER, assessment VARCHAR,
        completed_on DATE, employer VARCHAR, job_role VARCHAR, salary INTEGER,
        notes VARCHAR, referral_id VARCHAR, updated_by VARCHAR, updated_at TIMESTAMP)""",
]


def db_path() -> Path:
    return settings().db_path


class RegistryBusy(RuntimeError):
    """Another process (e.g. a CLI pipeline run) holds the database lock."""


@contextmanager
def connect(path: Path | None = None, read_only: bool = False):
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    # Another process holding the file lock: wait briefly instead of failing at once.
    for attempt in range(20):
        try:
            con = duckdb.connect(str(path), read_only=read_only)
            break
        except duckdb.IOException as e:
            if "lock" not in str(e).lower() or attempt == 19:
                raise RegistryBusy("The registry is being rebuilt by another process; try again in a moment.") from e
            time.sleep(0.25)
    try:
        yield con
    finally:
        con.close()


def init_schema(path: Path | None = None) -> None:
    with connect(path) as con:
        for ddl in PERSISTENT_DDL:
            con.execute(ddl)


def replace_table(name: str, df: pd.DataFrame, path: Path | None = None) -> None:
    with connect(path) as con:
        con.register("_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _df")
        con.unregister("_df")


def replace_tables(tables: dict[str, pd.DataFrame], keep_schema: dict[str, pd.DataFrame] | None = None,
                   path: Path | None = None) -> None:
    """Replace several tables in one transaction.

    `tables` are recreated from their DataFrames; `keep_schema` tables (the persistent
    ones created in PERSISTENT_DDL) keep their declared column types and only swap rows.
    """
    with connect(path) as con:
        con.execute("BEGIN")
        try:
            for name, df in tables.items():
                con.register("_df", df)
                con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _df")
                con.unregister("_df")
            for name, df in (keep_schema or {}).items():
                cols = [r[0] for r in con.execute(f"DESCRIBE {name}").fetchall()]
                con.register("_df", df[cols])
                con.execute(f"DELETE FROM {name}")
                con.execute(f"INSERT INTO {name} SELECT * FROM _df")
                con.unregister("_df")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise


def replace_rows(name: str, df: pd.DataFrame, path: Path | None = None) -> None:
    """Swap all rows of a persistent table, keeping its declared column types.

    (CREATE TABLE AS from a DataFrame would type an all-empty column as NULL.)
    """
    with connect(path) as con:
        cols = [r[0] for r in con.execute(f"DESCRIBE {name}").fetchall()]
        con.register("_df", df[cols])
        con.execute("BEGIN")
        con.execute(f"DELETE FROM {name}")
        con.execute(f"INSERT INTO {name} SELECT * FROM _df")
        con.execute("COMMIT")
        con.unregister("_df")


def query(sql: str, params: list | None = None, path: Path | None = None) -> pd.DataFrame:
    with connect(path) as con:
        return con.execute(sql, params or []).df()


def execute(sql: str, params: list | None = None, path: Path | None = None) -> None:
    with connect(path) as con:
        con.execute(sql, params or [])


def table_exists(name: str, path: Path | None = None) -> bool:
    p = Path(path or db_path())
    if not p.exists():
        return False
    with connect(p) as con:
        return bool(con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]).fetchone()[0])


def audit(actor: str, action: str, entity: str, entity_id: str, details: dict | None = None,
          path: Path | None = None) -> None:
    execute("INSERT INTO audit_log VALUES (?, ?, ?, ?, ?, ?)",
            [dt.datetime.now(), actor, action, entity, entity_id, json.dumps(details or {}, default=str)],
            path)


def pair_key(a: str, b: str) -> tuple[str, str, str]:
    l, r = sorted([a, b])
    return f"{l}|{r}", l, r
