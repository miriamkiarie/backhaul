"""Warehouse for real fleet data. Grain above each table."""
from __future__ import annotations

from pathlib import Path

import duckdb

from .ingest_core import LEDGER_SQL

SCHEMA = """
-- one job (a pickup), recorded by GPS
CREATE TABLE IF NOT EXISTS fact_job (
    job_id VARCHAR PRIMARY KEY, truck_id VARCHAR, ts TIMESTAMP, lat DOUBLE, lon DOUBLE, plant VARCHAR,
    source_sha VARCHAR
);
-- one truck
CREATE TABLE IF NOT EXISTS dim_truck (truck_id VARCHAR PRIMARY KEY, capacity_m3 DOUBLE);
"""


def connect(path: Path | str, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path = Path(path)
    if read_only:
        return duckdb.connect(str(path), read_only=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    con.execute(LEDGER_SQL)
    return con
