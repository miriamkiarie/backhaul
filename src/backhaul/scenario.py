"""Build a SIMULATED corridor of trucks and loads. Nothing here is real freight data."""
from __future__ import annotations

import numpy as np
import pandas as pd

HUB = "Mombasa"
INLAND = ["Nairobi", "Nakuru", "Eldoret", "Kisumu", "Malaba"]


def make_scenario(n_trucks: int = 20, n_days: int = 60, loads_per_day: float = 8.0,
                  backhaul_share: float = 0.5, seed: int = 20261216):
    """Headhaul loads go hub -> inland. Backhaul loads go inland -> hub, as a share of headhaul.

    backhaul_share = 0 means no return cargo exists (matching cannot help); 1 means balanced flow.
    """
    if not 0 <= backhaul_share <= 1:
        raise ValueError("backhaul_share must be in [0, 1]")
    rng = np.random.default_rng(seed)
    rows = []
    for day in range(n_days):
        n_head = rng.poisson(loads_per_day)
        n_back = rng.poisson(loads_per_day * backhaul_share)
        for _ in range(n_head):
            rows.append((day, HUB, str(rng.choice(INLAND))))
        for _ in range(n_back):
            rows.append((day, str(rng.choice(INLAND)), HUB))
    loads = pd.DataFrame(rows, columns=["day", "origin", "dest"])
    loads.insert(0, "load_id", range(len(loads)))
    trucks = pd.DataFrame({"truck_id": range(n_trucks), "home": HUB})
    return trucks, loads
