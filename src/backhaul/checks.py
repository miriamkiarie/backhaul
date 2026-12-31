"""Simple fraud and data-quality flags. Flags are leads for a human, never proof."""
from __future__ import annotations

import pandas as pd

from .geo import haversine_km


def flag_duplicate_loads(df: pd.DataFrame, keys=("origin", "dest", "day", "shipper")) -> pd.Series:
    """True for the 2nd and later rows sharing the same key (same shipper, route and day)."""
    return df.duplicated(subset=list(keys), keep="first")


def flag_impossible_speed(pings: pd.DataFrame, max_kmh: float = 140.0) -> pd.Series:
    """pings: columns truck_id, t (hours, numeric), lat, lon. True when speed from the previous
    ping of the same truck exceeds max_kmh (GPS spoofing or a bad clock)."""
    p = pings.sort_values(["truck_id", "t"])
    flags = pd.Series(False, index=p.index)
    for _, g in p.groupby("truck_id"):
        prev = None
        for idx, r in g.iterrows():
            if prev is not None:
                dt = r["t"] - prev["t"]
                d = haversine_km((prev["lat"], prev["lon"]), (r["lat"], r["lon"]))
                flags[idx] = (d > 0 and dt <= 0) or (dt > 0 and d / dt > max_kmh)
            prev = r
    return flags.reindex(pings.index)


def suppress_small_cells(counts: pd.Series, k: int = 5) -> pd.Series:
    """Hide counts below k (people or firms could be identified). Returns NaN for them."""
    return counts.where(counts >= k)
