"""Trip formats the ingestor accepts.

Format A, Kampala trips: fid, numberplate, date, time, lat, lon, plant  (one row per job)
Format B, trucks:        numberplate, volume                           (one row per truck, m3)
Format C, generic jobs:  truck_id, timestamp, lat, lon, plant          (your own fleet's export)
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from .ingest_core import Detector, RejectFile, read_header


def _cols(path: Path) -> set[str]:
    h = read_header(path)
    return {c.strip().strip('"') for c in h.split("\t" if "\t" in h else ",")}


def _check_and_merge(con: duckdb.DuckDBPyConnection, sha: str) -> int:
    bad = con.execute(
        "SELECT count(*) FROM stg_job WHERE ts IS NULL OR lat IS NULL OR lon IS NULL OR truck_id IS NULL"
    ).fetchone()[0]
    if bad:
        raise RejectFile(f"{bad} rows are missing a time, a position or a truck")
    out = con.execute(
        "SELECT count(*) FROM stg_job WHERE lat NOT BETWEEN -90 AND 90 OR lon NOT BETWEEN -180 AND 180"
    ).fetchone()[0]
    if out:
        raise RejectFile(f"{out} rows have impossible coordinates")
    dup = con.execute(
        "SELECT count(*) FROM (SELECT job_id FROM stg_job GROUP BY 1 HAVING count(*) > 1)"
    ).fetchone()[0]
    if dup:
        raise RejectFile(f"{dup} job ids appear more than once in the file")
    conflict = con.execute(
        "SELECT count(*) FROM stg_job s JOIN fact_job f USING (job_id) "
        "WHERE s.ts <> f.ts OR s.lat <> f.lat OR s.lon <> f.lon"
    ).fetchone()[0]
    if conflict:
        raise RejectFile(f"{conflict} jobs already stored with a different time or position")
    before = con.execute("SELECT count(*) FROM fact_job").fetchone()[0]
    con.execute(
        "INSERT INTO fact_job SELECT s.*, ? FROM stg_job s ANTI JOIN fact_job f USING (job_id)", [sha]
    )
    return con.execute("SELECT count(*) FROM fact_job").fetchone()[0] - before


def _kampala_load(path: Path, con, sha: str) -> int:
    con.execute("DROP TABLE IF EXISTS stg_job")
    con.execute(
        """CREATE TEMP TABLE stg_job AS
        SELECT 'kla-' || fid AS job_id, trim(numberplate) AS truck_id,
               TRY_CAST(date || ' ' || time AS TIMESTAMP) AS ts, TRY_CAST(lat AS DOUBLE) AS lat,
               TRY_CAST(lon AS DOUBLE) AS lon, trim(plant) AS plant
        FROM read_csv(?, header=true, all_varchar=true)""",
        [str(path)],
    )
    return _check_and_merge(con, sha)


def _generic_load(path: Path, con, sha: str) -> int:
    con.execute("DROP TABLE IF EXISTS stg_job")
    con.execute(
        """CREATE TEMP TABLE stg_job AS
        SELECT truck_id || '@' || timestamp AS job_id, trim(truck_id) AS truck_id,
               TRY_CAST(timestamp AS TIMESTAMP) AS ts, TRY_CAST(lat AS DOUBLE) AS lat,
               TRY_CAST(lon AS DOUBLE) AS lon, trim(plant) AS plant
        FROM read_csv(?, header=true, all_varchar=true)""",
        [str(path)],
    )
    return _check_and_merge(con, sha)


def _trucks_load(path: Path, con, sha: str) -> int:
    con.execute("DROP TABLE IF EXISTS stg_truck")
    con.execute(
        "CREATE TEMP TABLE stg_truck AS SELECT trim(numberplate) AS truck_id, "
        "TRY_CAST(volume AS DOUBLE) AS capacity_m3 FROM read_csv(?, header=true, all_varchar=true)",
        [str(path)],
    )
    if con.execute("SELECT count(*) FROM stg_truck WHERE capacity_m3 IS NULL OR capacity_m3 <= 0").fetchone()[
        0
    ]:
        raise RejectFile("some trucks have a missing or non-positive volume")
    con.execute("INSERT OR REPLACE INTO dim_truck SELECT * FROM stg_truck")
    return con.execute("SELECT count(*) FROM stg_truck").fetchone()[0]


def detectors() -> list[Detector]:
    return [
        Detector(
            "kampala_trips",
            lambda p: {"numberplate", "date", "time", "lat", "lon", "plant"} <= _cols(p),
            _kampala_load,
        ),
        Detector("trucks", lambda p: _cols(p) == {"numberplate", "volume"}, _trucks_load),
        Detector(
            "generic_jobs",
            lambda p: {"truck_id", "timestamp", "lat", "lon", "plant"} <= _cols(p),
            _generic_load,
        ),
    ]
