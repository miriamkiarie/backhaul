"""Distances. Town coordinates are approximate and must be verified before any real use."""
from __future__ import annotations

import math

EARTH_KM = 6371.0088

# [VERIFY] approximate town-centre coordinates (lat, lon), rounded; check against a map source.
TOWNS: dict[str, tuple[float, float]] = {
    "Mombasa": (-4.04, 39.67),
    "Nairobi": (-1.29, 36.82),
    "Nakuru": (-0.30, 36.07),
    "Eldoret": (0.51, 35.27),
    "Kisumu": (-0.09, 34.77),
    "Malaba": (0.64, 34.28),
    "Voi": (-3.40, 38.56),
    "Mtito Andei": (-2.69, 38.17),
}


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km between two (lat, lon) points in degrees."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


class RoadModel:
    """Road km = straight-line km x circuity. Circuity is an ASSUMPTION (default 1.2)."""

    def __init__(self, circuity: float = 1.2, towns: dict | None = None):
        if circuity < 1.0:
            raise ValueError("circuity must be at least 1 (roads cannot be shorter than straight lines)")
        self.circuity = circuity
        self.towns = TOWNS if towns is None else towns

    def km(self, a: str, b: str) -> float:
        if a == b:
            return 0.0
        for t in (a, b):
            if t not in self.towns:
                raise KeyError(f"unknown town: {t}")
        return haversine_km(self.towns[a], self.towns[b]) * self.circuity


class MatrixDistance:
    """Real road distances supplied by you: {(a, b): km}. Symmetric lookup."""

    def __init__(self, table: dict[tuple[str, str], float]):
        self.table = dict(table)

    def km(self, a: str, b: str) -> float:
        if a == b:
            return 0.0
        if (a, b) in self.table:
            return self.table[(a, b)]
        if (b, a) in self.table:
            return self.table[(b, a)]
        raise KeyError(f"no distance for {a}-{b}")
