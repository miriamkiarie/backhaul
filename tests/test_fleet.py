"""Tests for the real-fleet path: ingest, leg maths, what-if and the dashboard.

All data here is tiny and made up, only to check the code.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backhaul import fleet, formats, warehouse
from backhaul.ingest_core import Ingestor

APP = str(Path(__file__).resolve().parents[1] / "app" / "dashboard.py")
PLANTS = {"P1": [0.0, 0.0], "P2": [0.0, 0.2]}


def aged(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    t = time.time() - 60
    os.utime(path, (t, t))
    return path


TRIPS = (
    "fid,numberplate,date,time,lat,lon,plant\n"
    "1,T1,2015-01-01,08:00:00,0.0,0.01,P1\n"
    "2,T1,2015-01-01,10:00:00,0.0,0.03,P1\n"
    "3,T1,2015-01-01,10:05:00,0.0,0.19,P1\n"  # 5 min after job 2 but far away: GPS flag
    "4,T2,2015-01-01,09:00:00,0.0,0.18,P1\n"
)  # sent to the farther plant


@pytest.fixture
def env(tmp_path):
    con = warehouse.connect(tmp_path / "wh.duckdb")
    return tmp_path, con, Ingestor(tmp_path, con, formats.detectors(), min_age_s=5)


def test_ingest_kampala_and_trucks(env):
    root, con, ing = env
    aged(root / "data/inbox/trips.csv", TRIPS)
    aged(root / "data/inbox/trucks.csv", "numberplate,volume\nT1,3\nT2,5.5\n")
    res = {r.file: r for r in ing.run_once()}
    assert res["trips.csv"].kind == "kampala_trips" and res["trips.csv"].rows == 4
    assert res["trucks.csv"].kind == "trucks" and res["trucks.csv"].rows == 2


def test_same_file_twice_is_a_duplicate(env):
    root, con, ing = env
    aged(root / "data/inbox/a.csv", TRIPS)
    ing.run_once()
    aged(root / "data/inbox/b.csv", TRIPS)
    assert ing.run_once()[0].status == "duplicate"
    assert con.execute("SELECT count(*) FROM fact_job").fetchone()[0] == 4


def test_bad_coordinates_are_quarantined(env):
    root, con, ing = env
    aged(
        root / "data/inbox/bad.csv",
        "fid,numberplate,date,time,lat,lon,plant\n1,T1,2015-01-01,08:00:00,95,0,P1\n",
    )
    r = ing.run_once()[0]
    assert r.status == "quarantined" and "impossible coordinates" in r.reason
    assert (root / "data/quarantine/bad.csv.reason.txt").exists()


def test_leg_maths_by_hand(env):
    root, con, ing = env
    aged(root / "data/inbox/trips.csv", TRIPS)
    ing.run_once()
    j = fleet.build_legs(con, PLANTS, circuity=1.0, max_kmh=60).set_index("job_id")
    deg = 111.195  # km in one degree at the equator
    assert j.loc["kla-1", "loaded_km"] == pytest.approx(0.01 * deg, rel=1e-3)
    assert j.loc["kla-2", "empty_km"] == pytest.approx(0.03 * deg, rel=1e-3)  # P1 back out to job 2
    assert j.loc["kla-1", "empty_km"] != j.loc["kla-1", "empty_km"]  # first job of the day: unknown (NaN)
    assert j.loc["kla-4", "nearest_plant"] == "P2"
    assert j.loc["kla-4", "loaded_km_nearest"] == pytest.approx(0.02 * deg, rel=1e-3)
    assert bool(j.loc["kla-3", "speed_flag"]) and not bool(j.loc["kla-2", "speed_flag"])


def test_unknown_plant_stops_the_build(env):
    root, con, ing = env
    aged(root / "data/inbox/trips.csv", TRIPS)
    ing.run_once()
    with pytest.raises(RuntimeError, match="plants missing"):
        fleet.build_legs(con, {"P2": [0, 0.2]}, 1.0, 60)


def test_dashboard_renders(env, monkeypatch):
    root, con, ing = env
    aged(root / "data/inbox/trips.csv", TRIPS)
    ing.run_once()
    fleet.write_marts(con, fleet.build_legs(con, PLANTS, 1.35, 60))
    con.close()
    monkeypatch.setenv("BACKHAUL_WAREHOUSE", str(root / "wh.duckdb"))
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert any("farther treatment plant" in m.value for m in at.markdown)
    assert any("SIMULATED" in w.value for w in at.warning)


def test_dashboard_explains_what_to_do_when_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKHAUL_WAREHOUSE", str(tmp_path / "missing.duckdb"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and "No warehouse yet" in at.info[0].value


def test_far_away_job_is_set_aside_not_counted(env):
    root, con, ing = env
    aged(root / "data/inbox/trips.csv", TRIPS + "5,T2,2015-01-01,11:00:00,0.0,2.0,P1\n")  # ~200 km away
    ing.run_once()
    j = fleet.build_legs(con, PLANTS, 1.0, 60, max_km_from_plant=30)
    assert "kla-5" not in set(j.job_id) and list(j.attrs["outside_area"].job_id) == ["kla-5"]
    assert fleet.write_marts(con, j)["outside_area"] == 1
