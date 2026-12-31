"""Ingest every finished file in data/inbox (Kampala trips, trucks, or your own job export).

python scripts/ingest.py            one pass
python scripts/ingest.py --watch    keep watching every 10 seconds (Ctrl+C to stop)
python scripts/ingest.py --status   show what happened to every file so far
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from backhaul import config, formats, warehouse  # noqa: E402
from backhaul.ingest_core import Ingestor  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    cfg = config.load()
    con = warehouse.connect(config.ROOT / cfg["warehouse"])
    ing = Ingestor(config.ROOT, con, formats.detectors())
    if a.status:
        print(
            con.execute(
                "SELECT received_at, status, kind, rows_loaded, file_name, reason "
                "FROM ops_file_ledger ORDER BY received_at"
            )
            .df()
            .to_string(index=False)
        )
        print(
            con.execute(
                "SELECT count(*) AS jobs, count(DISTINCT truck_id) AS trucks, min(ts) AS first, "
                "max(ts) AS last FROM fact_job"
            )
            .df()
            .to_string(index=False)
        )
        return
    if a.watch:
        ing.watch()
        return
    results = ing.run_once()
    if not results:
        print("inbox is empty: drop trips.csv and trucks.csv into data/inbox")
    for r in results:
        print(f"{r.status:11s} {r.kind or '-':14s} rows={r.rows:<7d} {r.file}  {r.reason}")


if __name__ == "__main__":
    main()
