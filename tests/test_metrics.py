import math

from ctxfrontier.metrics import bootstrap_diff, frontier_area, ols_slope, pareto_front, quantile, wilson


def test_wilson_bounds():
    lo, hi = wilson(5, 10)
    assert 0.2 < lo < 0.5 < hi < 0.8
    assert wilson(0, 0) == (0.0, 1.0)


def test_pareto_front_drops_dominated_points():
    pts = [("a", 100, 0.5), ("b", 200, 0.4), ("c", 300, 0.9), ("d", 50, 0.2)]
    assert [p[0] for p in pareto_front(pts)] == ["d", "a", "c"]


def test_frontier_area_perfect_and_zero():
    assert frontier_area([("x", 10, 1.0)], 10, 1000) == 1.0
    assert frontier_area([("x", 1000, 1.0)], 10, 1000) == 0.0


def test_slope_quantile_bootstrap():
    assert ols_slope([1, 2, 3], [1.0, 0.8, 0.6]) == -0.2 or math.isclose(ols_slope([1, 2, 3], [1.0, 0.8, 0.6]), -0.2)
    assert quantile([1, 2, 3, 4], 0.5) == 2.5
    d, lo, hi = bootstrap_diff([1, 1, 1, 1], [0, 0, 0, 0])
    assert d == 1 and lo == 1 and hi == 1
