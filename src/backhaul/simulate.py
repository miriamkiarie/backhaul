"""Day-by-day fleet simulator. Unserved loads expire at the end of their day (an assumption)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .matching import BIG, POLICIES, cost_matrix


def simulate(trucks: pd.DataFrame, loads: pd.DataFrame, road, policy: str, *,
             max_pickup_km: float = 250.0, patience_days: int = 2, km_per_day: float = 500.0,
             litres_loaded_per_km: float = 0.45, litres_empty_per_km: float = 0.33,
             revenue_per_loaded_km: float = 1.0) -> dict:
    """Run one policy. policy is 'return_home' or a key of matching.POLICIES.

    return_home: every truck drives back empty to its home after each delivery and only
    takes loads that start at home. Other policies leave the truck where it delivered.
    """
    if policy != "return_home" and policy not in POLICIES:
        raise ValueError(f"unknown policy {policy}")
    loc = {int(r.truck_id): r.home for r in trucks.itertuples()}
    free_day = {int(r.truck_id): 0 for r in trucks.itertuples()}
    home = {int(r.truck_id): r.home for r in trucks.itertuples()}
    idle_since = dict.fromkeys(loc, 0)
    loaded_km = empty_km = 0.0
    served = 0
    served_ids: list[int] = []
    for day, today in loads.groupby("day"):
        for t in loc:  # a stranded truck gives up waiting and drives home EMPTY (this cost is counted)
            if free_day[t] <= day and loc[t] != home[t] and day - idle_since[t] >= patience_days:
                back = road.km(loc[t], home[t])
                empty_km += back
                loc[t] = home[t]
                free_day[t] = day + max(1, math.ceil(back / km_per_day))
                idle_since[t] = free_day[t]
        avail = [t for t in loc if free_day[t] <= day]
        if not avail or today.empty:
            continue
        today = today.reset_index(drop=True)
        cost = cost_matrix([loc[t] for t in avail], today["origin"].tolist(), road, max_pickup_km)
        pairs = _pairs(policy, cost)
        for i, j in pairs:
            t = avail[i]
            ld = today.iloc[j]
            pick = road.km(loc[t], ld["origin"])
            haul = road.km(ld["origin"], ld["dest"])
            empty_km += pick
            loaded_km += haul
            leg = pick + haul
            if policy == "return_home":
                back = road.km(ld["dest"], home[t])
                empty_km += back
                leg += back
                loc[t] = home[t]
            else:
                loc[t] = ld["dest"]
            free_day[t] = day + max(1, math.ceil(leg / km_per_day))
            idle_since[t] = free_day[t]
            served += 1
            served_ids.append(int(ld["load_id"]))
    total = loaded_km + empty_km
    return {
        "policy": policy, "loads": len(loads), "served": served,
        "service_rate": served / len(loads) if len(loads) else float("nan"),
        "loaded_km": loaded_km, "empty_km": empty_km,
        "empty_km_ratio": empty_km / total if total else float("nan"),
        "fuel_litres": loaded_km * litres_loaded_per_km + empty_km * litres_empty_per_km,
        "revenue": loaded_km * revenue_per_loaded_km, "served_ids": served_ids,
    }


def _pairs(policy: str, cost: np.ndarray):
    if policy == "return_home":
        # a truck sitting at home can only take loads that start at home (pickup distance 0)
        return POLICIES["greedy"](np.where(cost == 0, cost, BIG))
    return POLICIES[policy](cost)
