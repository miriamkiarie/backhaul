import numpy as np
import pandas as pd
import pytest

from backhaul.checks import flag_duplicate_loads, flag_impossible_speed, suppress_small_cells
from backhaul.geo import TOWNS, MatrixDistance, RoadModel, haversine_km
from backhaul.matching import BIG, cost_matrix, greedy_by_load, nearest_first, optimal
from backhaul.scenario import make_scenario
from backhaul.simulate import simulate


def test_haversine_equator_degree():
    # one degree of longitude on the equator is 2*pi*R/360 = 111.195 km
    assert haversine_km((0, 0), (0, 1)) == pytest.approx(111.195, abs=0.01)


def test_nairobi_mombasa_plausible():
    d = haversine_km(TOWNS["Nairobi"], TOWNS["Mombasa"])
    assert 430 < d < 450


def test_road_model_rejects_short_circuity_and_unknown_town():
    with pytest.raises(ValueError):
        RoadModel(0.9)
    with pytest.raises(KeyError):
        RoadModel().km("Nairobi", "Atlantis")


def test_matrix_distance_symmetric():
    m = MatrixDistance({("A", "B"): 10.0})
    assert m.km("B", "A") == 10.0 and m.km("A", "A") == 0.0


COST = np.array([[1.0, 2.0], [2.0, 100.0]])  # trucks x loads


def test_greedy_is_worse_than_optimal_on_classic_case():
    g = greedy_by_load(COST)
    o = optimal(COST)
    assert sum(COST[i, j] for i, j in g) == 101.0  # load0 takes truck0, load1 left with truck1
    assert sum(COST[i, j] for i, j in o) == 4.0


def test_nearest_first_between():
    n = nearest_first(COST)
    assert sum(COST[i, j] for i, j in n) == 101.0


def test_optimal_never_worse_than_greedy_random():
    rng = np.random.default_rng(1)
    for _ in range(50):
        c = rng.uniform(0, 100, size=(6, 6))
        assert sum(c[i, j] for i, j in optimal(c)) <= sum(c[i, j] for i, j in greedy_by_load(c)) + 1e-9


def test_optimal_serves_max_loads_then_min_km():
    c = np.array([[1.0, BIG], [5.0, BIG]])  # only load 0 reachable; both trucks could take it
    assert optimal(c) == [(0, 0)]
    c2 = np.array([[1.0, BIG], [BIG, 9.0]])
    assert sorted(optimal(c2)) == [(0, 0), (1, 1)]


def test_cost_matrix_cap():
    road = MatrixDistance({("A", "B"): 200.0})
    m = cost_matrix(["A"], ["B"], road, 150.0)
    assert m[0, 0] == BIG


def _tiny(road_pairs):
    trucks = pd.DataFrame({"truck_id": [0], "home": ["H"]})
    loads = pd.DataFrame({"load_id": [0, 1], "day": [0, 5], "origin": ["H", "X"], "dest": ["X", "H"]})
    return trucks, loads, MatrixDistance(road_pairs)


def test_simulator_return_home_hand_check():
    trucks, loads, road = _tiny({("H", "X"): 100.0})
    r = simulate(trucks, loads, road, "return_home")
    # day0: load H->X: loaded 100, empty back 100. day5: load starts at X, truck at H -> cannot serve
    assert (r["loaded_km"], r["empty_km"], r["served"]) == (100.0, 100.0, 1)
    assert r["empty_km_ratio"] == 0.5


def test_simulator_backhaul_policy_improves():
    trucks, loads, road = _tiny({("H", "X"): 100.0})
    r = simulate(trucks, loads, road, "optimal", patience_days=99)
    # day0 H->X loaded 100; truck stays at X; day5 load X->H loaded 100; zero empty
    assert (r["loaded_km"], r["empty_km"], r["served"]) == (200.0, 0.0, 2)
    assert r["empty_km_ratio"] == 0.0


def test_conservation_and_no_double_booking():
    trucks, loads = make_scenario(n_trucks=5, n_days=30, seed=3)
    road = RoadModel()
    for pol in ("return_home", "greedy", "nearest_first", "optimal"):
        r = simulate(trucks, loads, road, pol)
        assert r["served"] <= len(loads) == r["loads"]
        assert len(set(r["served_ids"])) == r["served"]
        assert r["fuel_litres"] > 0 and 0 <= r["empty_km_ratio"] <= 1


def test_optimal_not_worse_than_return_home_on_ratio_when_backhaul_exists():
    trucks, loads = make_scenario(n_trucks=15, n_days=60, backhaul_share=1.0, seed=7)
    road = RoadModel()
    base = simulate(trucks, loads, road, "return_home")
    opt = simulate(trucks, loads, road, "optimal")
    assert opt["empty_km_ratio"] < base["empty_km_ratio"]


def test_no_backhaul_means_no_magic():
    trucks, loads = make_scenario(n_trucks=15, n_days=60, backhaul_share=0.0, seed=7)
    road = RoadModel()
    base = simulate(trucks, loads, road, "return_home")
    assert base["empty_km_ratio"] >= 0.5 - 1e-9  # every loaded leg is followed by an equal empty return


def test_scenario_validation_and_determinism():
    with pytest.raises(ValueError):
        make_scenario(backhaul_share=1.5)
    a = make_scenario(seed=1)[1]
    b = make_scenario(seed=1)[1]
    assert a.equals(b)


def test_unknown_policy():
    trucks, loads, road = _tiny({("H", "X"): 100.0})
    with pytest.raises(ValueError):
        simulate(trucks, loads, road, "magic")


def test_duplicate_flag():
    df = pd.DataFrame({"origin": ["A", "A"], "dest": ["B", "B"], "day": [1, 1], "shipper": ["s", "s"]})
    assert flag_duplicate_loads(df).tolist() == [False, True]


def test_speed_flag():
    # 0.5 degree of longitude on the equator is 55.6 km. In 1 h that is fine; in 0.1 h it is 556 km/h.
    pings = pd.DataFrame({"truck_id": [1, 1, 1], "t": [0.0, 1.0, 1.1],
                          "lat": [0.0, 0.0, 0.0], "lon": [0.0, 0.5, 1.0]})
    assert flag_impossible_speed(pings, max_kmh=140).tolist() == [False, False, True]


def test_small_cell_suppression():
    s = suppress_small_cells(pd.Series([2, 9]), k=5)
    assert np.isnan(s.iloc[0]) and s.iloc[1] == 9


def test_stranded_truck_returns_home_and_cost_is_counted():
    trucks, loads, road = _tiny({("H", "X"): 100.0})
    r = simulate(trucks, loads, road, "optimal", patience_days=2)
    # truck waits at X from day 1; by day 5 it has given up and driven home empty (100 km),
    # so the day-5 load starting at X is missed
    assert (r["loaded_km"], r["empty_km"], r["served"]) == (100.0, 100.0, 1)
