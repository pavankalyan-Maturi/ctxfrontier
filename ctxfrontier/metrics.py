"""Statistics used in reports. Pure Python + stdlib (no numpy needed)."""
from __future__ import annotations

import math
import random
from statistics import mean
from typing import Iterable, Sequence


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion (k successes of n)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def quantile(xs: Sequence[float], q: float) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def bootstrap_diff(a: Sequence[float], b: Sequence[float], iters: int = 2000, seed: int = 0,
                   paired: bool = True) -> tuple[float, float, float]:
    """Mean(a) - mean(b) with a 95% percentile bootstrap CI. Paired by index if paired."""
    rng = random.Random(seed)
    if not a or not b:
        return (float("nan"),) * 3
    if paired and len(a) == len(b):
        d = [x - y for x, y in zip(a, b)]
        stats = sorted(mean(rng.choice(d) for _ in d) for _ in range(iters))
        est = mean(d)
    else:
        stats = sorted(mean(rng.choice(a) for _ in a) - mean(rng.choice(b) for _ in b) for _ in range(iters))
        est = mean(a) - mean(b)
    return est, stats[int(0.025 * iters)], stats[int(0.975 * iters) - 1]


def pareto_front(points: Iterable[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """points = (label, cost_x, quality_y); lower x and higher y are better.
    Returns the non-dominated points sorted by x."""
    pts = sorted(points, key=lambda p: (p[1], -p[2]))
    front, best = [], -math.inf
    for p in pts:
        if p[2] > best:
            front.append(p)
            best = p[2]
    return front


def frontier_area(front: list[tuple[str, float, float]], x_min: float, x_max: float, log: bool = True) -> float:
    """Normalised area under a Pareto frontier (a 2-D hypervolume): x is mapped to
    [0,1] (log scale by default) between x_min and x_max; the frontier is a step
    function, quality held from each point to the right. 1.0 = perfect quality at
    the cheapest observed cost."""
    if not front or x_max <= x_min:
        return 0.0
    f = (lambda x: math.log(x)) if log else (lambda x: x)
    lo, hi = f(max(x_min, 1e-9)), f(max(x_max, 1e-9))
    area = 0.0
    for i, (_, x, y) in enumerate(front):
        x0 = (f(max(x, 1e-9)) - lo) / (hi - lo)
        x1 = 1.0 if i + 1 == len(front) else (f(max(front[i + 1][1], 1e-9)) - lo) / (hi - lo)
        area += max(0.0, x1 - max(0.0, x0)) * y
    return area


def ols_slope(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Least-squares slope; used for accuracy vs log2(context size) (degradation slope)."""
    if len(xs) < 2:
        return None
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return None if sxx == 0 else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


def quality_per_1k(acc: float, input_tokens: float) -> float:
    return acc / max(input_tokens / 1000.0, 1e-9)
