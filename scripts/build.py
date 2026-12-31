"""Turn stored jobs into loaded and empty legs, then write the marts the dashboard reads.

python scripts/build.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backhaul import config, fleet, warehouse  # noqa: E402


def main() -> None:
    cfg = config.load()
    con = warehouse.connect(config.ROOT / cfg["warehouse"])
    jobs = fleet.build_legs(
        con, cfg["plants"], cfg["city_circuity"], cfg["max_city_kmh"], cfg["max_km_from_plant"]
    )
    s = fleet.write_marts(con, jobs)
    share = s["empty_km"] / (s["empty_km"] + s["loaded_km_chained"])
    print(f"{s['jobs']:.0f} jobs, {s['trucks']:.0f} trucks, {s['first_day']} to {s['last_day']}")
    print(f"empty share of km between jobs: {share:.1%}")
    print(f"jobs not taken to the nearest plant: {s['jobs_not_to_nearest']:.0f}")
    print(f"jobs set aside as outside the service area: {s['outside_area']:.0f}")
    print(f"GPS speed flags (> {cfg['max_city_kmh']} km/h implied): {s['speed_flags']:.0f}")
    con.close()


if __name__ == "__main__":
    main()
