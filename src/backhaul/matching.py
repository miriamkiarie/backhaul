"""Matching policies for one day. Each returns a list of (truck_index, load_index) pairs."""
from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

BIG = 1e6


def cost_matrix(truck_locs, load_origins, road, max_pickup_km: float) -> np.ndarray:
    """Empty km a truck must drive to reach a load's origin; BIG if beyond max_pickup_km."""
    m = np.empty((len(truck_locs), len(load_origins)))
    for i, t in enumerate(truck_locs):
        for j, o in enumerate(load_origins):
            d = road.km(t, o)
            m[i, j] = d if d <= max_pickup_km else BIG
    return m


def greedy_by_load(cost: np.ndarray) -> list[tuple[int, int]]:
    """Take loads in order; each grabs the nearest still-free truck."""
    free = set(range(cost.shape[0]))
    out = []
    for j in range(cost.shape[1]):
        if not free:
            break
        i = min(free, key=lambda k: cost[k, j])
        if cost[i, j] < BIG:
            out.append((i, j))
            free.remove(i)
    return out


def nearest_first(cost: np.ndarray) -> list[tuple[int, int]]:
    """Repeatedly pick the single cheapest remaining truck-load pair."""
    c = cost.copy()
    out = []
    while c.size and c.min() < BIG:
        i, j = np.unravel_index(np.argmin(c), c.shape)
        out.append((int(i), int(j)))
        c[i, :] = BIG
        c[:, j] = BIG
    return out


def optimal(cost: np.ndarray) -> list[tuple[int, int]]:
    """Hungarian algorithm. Serving a load is worth more than any possible empty-km saving,
    so it first maximises loads served and then minimises total empty km."""
    if cost.size == 0:
        return []
    finite = np.where(cost < BIG, cost, 0.0)
    bonus = finite.max() * cost.shape[0] + 1.0  # larger than any total of km, so count dominates
    adj = np.where(cost < BIG, cost - bonus, BIG)
    rows, cols = linear_sum_assignment(adj)
    return [(int(i), int(j)) for i, j in zip(rows, cols, strict=True) if cost[i, j] < BIG]


POLICIES = {"greedy": greedy_by_load, "nearest_first": nearest_first, "optimal": optimal}
