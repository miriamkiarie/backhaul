"""Real fleet trips: turn GPS job points into loaded and empty legs.

The Kampala data records where each truck emptied a pit latrine or septic tank (a job), and
which treatment plant the load went to. So for each truck and day, in time order:

    job 1 --loaded--> plant --empty--> job 2 --loaded--> plant --empty--> job 3 ...

The empty legs are what this project tries to shrink. The first job of a day starts from an
unknown depot, so only empty legs BETWEEN jobs are counted (a stated, conservative choice).
Sludge trucks cannot carry a return load, so here the lever is shorter empty legs (which job
next, which plant), not backhaul cargo. Same metric as the freight corridor, different lever.
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

R_KM = 6371.0088


def hav(lat1, lon1, lat2, lon2) -> np.ndarray:
    la1, lo1, la2, lo2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_KM * np.arcsin(np.sqrt(h))


def build_legs(
    con: duckdb.DuckDBPyConnection,
    plants: dict[str, list[float]],
    circuity: float,
    max_kmh: float,
    max_km_from_plant: float = 30.0,
) -> pd.DataFrame:
    """One row per job inside the service area, with its legs. Jobs farther than max_km_from_plant
    (straight line) from every plant are left out and counted in jobs.attrs["outside_area"]: they are
    out-of-town trips or GPS errors, and one of them would make a whole day look absurd."""
    jobs = con.execute(
        "SELECT job_id, truck_id, ts, lat, lon, plant FROM fact_job ORDER BY truck_id, ts"
    ).df()
    if jobs.empty:
        raise RuntimeError("no jobs: ingest a trips file first")
    unknown = set(jobs.plant.dropna()) - set(plants)
    if unknown:
        raise RuntimeError(f"plants missing from configs/project.yaml: {sorted(unknown)}")
    coords0 = np.array(list(plants.values()))
    straight = np.stack([hav(jobs.lat, jobs.lon, la, lo) for la, lo in coords0], axis=1).min(axis=1)
    outside = jobs[straight > max_km_from_plant]
    jobs = jobs[straight <= max_km_from_plant].reset_index(drop=True)
    jobs["ts"] = pd.to_datetime(jobs.ts)
    jobs["day"] = jobs.ts.dt.date
    p = pd.DataFrame(plants, index=["plat", "plon"]).T
    jobs = jobs.join(p, on="plant")
    names, coords = list(plants), np.array(list(plants.values()))
    # loaded leg: job -> its recorded plant, and -> the nearest plant (what-if)
    jobs["loaded_km"] = hav(jobs.lat, jobs.lon, jobs.plat, jobs.plon) * circuity
    d_all = np.stack([hav(jobs.lat, jobs.lon, la, lo) for la, lo in coords], axis=1) * circuity
    jobs["nearest_plant"] = [names[i] for i in d_all.argmin(axis=1)]
    jobs["loaded_km_nearest"] = d_all.min(axis=1)
    # empty leg: previous job's plant -> this job, same truck, same day
    g = jobs.groupby(["truck_id", "day"])
    prev_plat, prev_plon = g.plat.shift(), g.plon.shift()
    prev_near = g.nearest_plant.shift()
    jobs["empty_km"] = hav(prev_plat, prev_plon, jobs.lat, jobs.lon) * circuity
    near_xy = p.reindex(prev_near.fillna(names[0])).to_numpy()
    jobs["empty_km_nearest"] = np.where(
        prev_near.isna(), np.nan, hav(near_xy[:, 0], near_xy[:, 1], jobs.lat, jobs.lon) * circuity
    )
    # GPS sanity: could the truck have driven plant -> job in the time between jobs?
    gap_h = g.ts.diff().dt.total_seconds() / 3600
    need_h = (g.loaded_km.shift() + jobs.empty_km) / max_kmh
    jobs["speed_flag"] = (gap_h > 0) & (need_h > gap_h)
    jobs.attrs["outside_area"] = outside[["job_id", "truck_id", "ts", "lat", "lon", "plant"]]
    return jobs


def write_marts(con: duckdb.DuckDBPyConnection, jobs: pd.DataFrame) -> dict:
    con.register(
        "jobs_df",
        jobs[
            [
                "job_id",
                "truck_id",
                "day",
                "ts",
                "lat",
                "lon",
                "plant",
                "nearest_plant",
                "loaded_km",
                "loaded_km_nearest",
                "empty_km",
                "empty_km_nearest",
                "speed_flag",
            ]
        ],
    )
    con.execute("CREATE OR REPLACE TABLE mart_job_legs AS SELECT * FROM jobs_df")
    con.register(
        "outside_df",
        jobs.attrs.get("outside_area", jobs.head(0)[["job_id", "truck_id", "ts", "lat", "lon", "plant"]]),
    )
    con.execute("CREATE OR REPLACE TABLE mart_outside_area AS SELECT * FROM outside_df")
    con.execute("""CREATE OR REPLACE TABLE mart_truck_day AS
        SELECT truck_id, day, count(*) AS jobs, sum(loaded_km) AS loaded_km, sum(empty_km) AS empty_km,
               sum(empty_km_nearest) AS empty_km_nearest, sum(loaded_km_nearest) AS loaded_km_nearest
        FROM mart_job_legs GROUP BY ALL""")
    s = (
        con.execute("""SELECT count(*) AS jobs, count(DISTINCT truck_id) AS trucks, min(day) AS first_day,
               max(day) AS last_day,
               sum(loaded_km) AS loaded_km,
               sum(empty_km) FILTER (WHERE empty_km IS NOT NULL) AS empty_km,
               sum(loaded_km) FILTER (WHERE empty_km IS NOT NULL) AS loaded_km_chained,
               sum(empty_km_nearest) AS empty_km_nearest,
               sum(loaded_km_nearest) FILTER (WHERE empty_km IS NOT NULL) AS loaded_km_nearest_chained,
               count(*) FILTER (WHERE plant <> nearest_plant) AS jobs_not_to_nearest,
               count(*) FILTER (WHERE speed_flag) AS speed_flags,
               (SELECT count(*) FROM mart_outside_area) AS outside_area
        FROM mart_job_legs""")
        .df()
        .iloc[0]
        .to_dict()
    )
    return s
