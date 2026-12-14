"""Pre-registered, falsifiable hypotheses and how each is scored from logs.

Each hypothesis names its comparison, its success criterion and the data it
needs. `evaluate(records)` returns one row per hypothesis with the measured
numbers and a verdict: SUPPORTED, REFUTED, INCONCLUSIVE (CI too wide) or
NO DATA. Verdicts on the MOCK backend only show the harness computes them; they
are not evidence about models.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import mean
from typing import Any, Callable

from .metrics import bootstrap_diff, quantile, wilson

Rec = dict[str, Any]


@dataclass
class Hypothesis:
    hid: str
    title: str
    claim: str
    needs: str
    test: Callable[[list[Rec]], tuple[str, str]]   # -> (measured, verdict)


def _sel(recs, workload, strategy, mode="quality", **params):
    out = [r for r in recs if r["workload"] == workload and _match(r["strategy"], strategy) and r.get("mode") == mode
           and not r.get("error") and all(r["params"].get(k) == v for k, v in params.items())]
    return out


def _match(have: str, want: str) -> bool:
    """`summary` matches `summary:10`; a spec with an argument must match exactly."""
    return have == want or (":" not in want and have.split(":")[0] == want)


def _by_item(rs: list[Rec], key="correct", item=lambda r: r["item_id"]) -> dict[str, float]:
    """Mean of `key` per item, averaging over repeats, so repeats never count as extra items
    (the bootstrap resamples items, the unit we sample)."""
    acc: dict[str, list[float]] = {}
    for r in rs:
        acc.setdefault(item(r), []).append(r[key])
    return {k: mean(v) for k, v in acc.items()}


def _paired(a: list[Rec], b: list[Rec], key="correct", item=lambda r: r["item_id"]):
    da, db = _by_item(a, key, item), _by_item(b, key, item)
    ks = sorted(set(da) & set(db))
    return [da[k] for k in ks], [db[k] for k in ks]


def _ci_stat(xs: list[float], stat=mean, iters: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Statistic with a 95% percentile bootstrap CI over the values (items)."""
    import random
    rng = random.Random(seed)
    bs = sorted(stat([rng.choice(xs) for _ in xs]) for _ in range(iters))
    return stat(xs), bs[int(0.025 * iters)], bs[int(0.975 * iters) - 1]


def _sep_stat(name: str, x: list[float], y: list[float], stat=mean, fmt="{:.0f}") -> str:
    """Two arms' statistic with bootstrap CIs and whether the CIs separate."""
    if not x or not y:
        return ""
    a, b = _ci_stat(x, stat), _ci_stat(y, stat)
    f = lambda t: f"{fmt.format(t[0])} [{fmt.format(t[1])}, {fmt.format(t[2])}]"
    sep = a[1] > b[2] or b[1] > a[2]
    return f"; {name} {f(a)} vs {f(b)}, CIs {'separate' if sep else 'overlap'}"


def _separation(x: list[float], y: list[float]) -> str:
    """Per-arm 95% Wilson intervals over items and whether they overlap. Non-overlap is
    a stricter bar than the paired test and is reported for the two headline hypotheses."""
    if not x or not y:
        return ""
    a, b = wilson(sum(x), len(x)), wilson(sum(y), len(y))
    sep = a[0] > b[1] or b[0] > a[1]
    return (f"; arms {mean(x):.2f} [{a[0]:.2f}, {a[1]:.2f}] vs {mean(y):.2f} [{b[0]:.2f}, {b[1]:.2f}], "
            f"n={len(x)} items, CIs {'separate' if sep else 'overlap'}")


def _sizes(recs, workload):
    return sorted({r["params"]["size"] for r in recs if r["workload"] == workload})


def _fmt(d, lo, hi):
    return f"{d:+.2f} [{lo:+.2f}, {hi:+.2f}]"


def _verdict_noninferior(d, lo, hi, margin):
    """a is not worse than b by more than `margin`."""
    if lo >= -margin:
        return "SUPPORTED"
    if hi < -margin:
        return "REFUTED"
    return "INCONCLUSIVE"


def _verdict_superior(d, lo, hi, delta):
    if lo >= delta:
        return "SUPPORTED"
    if hi < delta:
        return "REFUTED"
    return "INCONCLUSIVE"


def _tok(rs, key="input_tokens"):
    return mean(r[key] for r in rs) if rs else math.nan


# --------------------------------------------------------------------------- tests
def h1(recs):
    out, verdicts = [], []
    for s in _sizes(recs, "w1_tabular"):
        a = _sel(recs, "w1_tabular", "full:csv", size=s, output_mode="plain")
        b = _sel(recs, "w1_tabular", "full:json", size=s, output_mode="plain")
        x, y = _paired(a, b)
        if not x:
            continue
        d, lo, hi = bootstrap_diff(x, y)
        ratio = _tok(a) / _tok(b)
        v = _verdict_noninferior(d, lo, hi, 0.05)
        v = v if ratio <= 0.6 or v != "SUPPORTED" else "REFUTED"
        verdicts.append(v)
        out.append(f"{s} rows: acc {_fmt(d, lo, hi)}, tokens x{ratio:.2f}")
    return _combine(out, verdicts)


def h2(recs):
    out, verdicts, cross = [], [], None
    for s in _sizes(recs, "w1_tabular"):
        a = _sel(recs, "w1_tabular", "schema", size=s, output_mode="plain")
        b = _sel(recs, "w1_tabular", "full:csv", size=s, output_mode="plain")
        x, y = _paired(a, b)
        if not x:
            continue
        d, lo, hi = bootstrap_diff(x, y)
        if cross is None and mean(x) >= mean(y):
            cross = s
        top = s == max(_sizes(recs, "w1_tabular"))
        out.append(f"{s} rows: acc {_fmt(d, lo, hi)}, tokens x{_tok(a) / _tok(b):.2f}"
                   + (_separation(x, y) if top else ""))
        verdicts.append(_verdict_noninferior(d, lo, hi, 0.05) if s == max(_sizes(recs, "w1_tabular")) else None)
    out.append(f"crossover N = {cross if cross is not None else 'none observed'}")
    return _combine(out, [v for v in verdicts if v])


def _decay(recs, workload, a_s, b_s, margin=0.10, tok_ratio=0.5):
    sizes = _sizes(recs, workload)
    if not sizes:
        return "no data", "NO DATA"
    s = sizes[-1]
    a, b = _sel(recs, workload, a_s, size=s), _sel(recs, workload, b_s, size=s)
    x, y = _paired(a, b)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    ratio = _tok(a) / _tok(b)
    v = _verdict_noninferior(d, lo, hi, margin)
    if v == "SUPPORTED" and ratio > tok_ratio:
        v = "REFUTED"
    return f"{workload} @{s}: {a_s} - {b_s} acc {_fmt(d, lo, hi)}, tokens x{ratio:.2f}", v


def h3(recs):
    m1, v1 = _decay(recs, "w2_support", "summary", "full")
    m2, v2 = _decay(recs, "w4_agent", "typed", "full", margin=0.0, tok_ratio=0.25)
    return _combine([m1, m2], [v for v in (v1, v2) if v != "NO DATA"])


def h4(recs):
    sizes = _sizes(recs, "w5_handoff")
    if not sizes:
        return "no data", "NO DATA"
    s = sizes[-1]
    a, b = _sel(recs, "w5_handoff", "typed", size=s), _sel(recs, "w5_handoff", "summary", size=s)
    x, y = _paired(a, b)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    v = _verdict_noninferior(d, lo, hi, 0.0)
    if v == "SUPPORTED" and _tok(a) >= _tok(b):
        v = "REFUTED"
    return f"@{s}: typed - summary acc {_fmt(d, lo, hi)}, tokens {_tok(a):.0f} vs {_tok(b):.0f}", v


def h5(recs):
    a = [r for r in recs if r["workload"] == "w1_tabular" and r["params"].get("output_mode") == "ids"
         and r["strategy"] == "full:csv" and r.get("mode") == "quality" and not r.get("error")]
    b = [r for r in recs if r["workload"] == "w1_tabular" and r["params"].get("output_mode") == "prose"
         and r["strategy"] == "full:csv" and r.get("mode") == "quality" and not r.get("error")]
    pair = lambda r: r["item_id"].rsplit("-", 1)[0]
    x, y = _paired(a, b, item=pair)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    oa, ob = _by_item(a, "output_tokens", pair), _by_item(b, "output_tokens", pair)
    ks = sorted(set(oa) & set(ob))
    ratio = mean(ob[k] for k in ks) / max(1, mean(oa[k] for k in ks))
    v = _verdict_noninferior(d, lo, hi, 0.05)
    if v == "SUPPORTED" and ratio < 5:
        v = "REFUTED"
    lat = [r for r in recs if r.get("mode") == "latency" and r["workload"] == "w1_tabular"
           and r["params"].get("qtype") == "ids"]
    extra = ""
    if lat:
        xa = [r["latency_s"] for r in lat if r["params"].get("output_mode") == "ids"]
        xb = [r["latency_s"] for r in lat if r["params"].get("output_mode") == "prose"]
        if xa and xb:
            p50 = lambda v: quantile(v, 0.5)
            extra = _sep_stat("p50 latency s", xa, xb, stat=p50, fmt="{:.2f}")
    tokens = _sep_stat("output tokens/item", [oa[k] for k in ks], [ob[k] for k in ks])
    return f"ids - prose acc {_fmt(d, lo, hi)} (n={len(x)} items){tokens}; prose uses x{ratio:.1f} output tokens{extra}", v


def h6(recs):
    sizes = _sizes(recs, "w3_multihop")
    if not sizes:
        return "no data", "NO DATA"
    s = sizes[-1]
    a, b = _sel(recs, "w3_multihop", "lingua", size=s), _sel(recs, "w3_multihop", "lingua_qi", size=s)
    x, y = _paired(a, b)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    cache = mean(r["cache_read_tokens"] for r in b) if b else 0
    return (f"@{s}: query-aware - query-independent acc {_fmt(d, lo, hi)}; QI cache-read tokens/item {cache:.0f}",
            _verdict_superior(d, lo, hi, 0.0))


def h7(recs):
    sizes = _sizes(recs, "w3_multihop")
    if not sizes:
        return "no data", "NO DATA"
    s = sizes[-1]
    a = [r for r in _sel(recs, "w3_multihop", "toc", size=s) if r["params"].get("hops") == 3]
    b = [r for r in _sel(recs, "w3_multihop", "rag:8", size=s) if r["params"].get("hops") == 3]
    x, y = _paired(a, b)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    calls = mean(r["n_calls"] for r in a)
    return f"3-hop @{s}: toc - rag:8 acc {_fmt(d, lo, hi)}; toc uses {calls:.1f} calls/question", \
        _verdict_superior(d, lo, hi, 0.15)


def h8(recs):
    sizes = _sizes(recs, "w3_multihop")
    if not sizes:
        return "no data", "NO DATA"
    s = sizes[-1]
    a, b = _sel(recs, "w3_multihop", "cache", size=s), _sel(recs, "w3_multihop", "full", size=s)
    x, y = _paired(a, b)
    if not x:
        return "no data", "NO DATA"
    d, lo, hi = bootstrap_diff(x, y)
    ca, cb = mean(r["cost_usd"] for r in a), mean(r["cost_usd"] for r in b)
    v = _verdict_noninferior(d, lo, hi, 0.05)
    if v == "SUPPORTED" and ca > 0.5 * cb:
        v = "REFUTED"
    la = [r for r in recs if r.get("mode") == "latency" and r["workload"] == "w3_multihop" and r["strategy"] == "cache"]
    lb = [r for r in recs if r.get("mode") == "latency" and r["workload"] == "w3_multihop" and r["strategy"] == "full"]
    extra = ""
    if la and lb:
        extra = (f"; p50 TTFT {quantile([r['ttft_s'] for r in la], 0.5):.2f}s vs "
                 f"{quantile([r['ttft_s'] for r in lb], 0.5):.2f}s")
    return f"@{s}: cache - full acc {_fmt(d, lo, hi)}; cost/q ${ca:.5f} vs ${cb:.5f}{extra}", v


def _combine(parts, verdicts):
    if not parts:
        return "no data", "NO DATA"
    if not verdicts:
        return "; ".join(parts), "NO DATA"
    if all(v == "SUPPORTED" for v in verdicts):
        v = "SUPPORTED"
    elif any(v == "REFUTED" for v in verdicts):
        v = "REFUTED" if all(v != "SUPPORTED" for v in verdicts) else "MIXED"
    else:
        v = "INCONCLUSIVE"
    return "; ".join(parts), v


HYPOTHESES = [
    Hypothesis("H1", "Table format at equal rows",
               "CSV uses <=60% of JSON's input tokens and is at most 5 points less accurate.",
               "W1, full:csv vs full:json", h1),
    Hypothesis("H2", "Schema card + code vs raw rows",
               "At the largest table, schema card + harness-executed query is at most 5 points less accurate than raw CSV; "
               "report the row count N where it first matches raw CSV.",
               "W1, schema vs full:csv", h2),
    Hypothesis("H3", "Multi-turn decay and state",
               "At the longest chat, a rolling summary stays within 10 points of full context at <=50% of its tokens (W2); "
               "typed state slots are no less accurate than full context on superseded values at <=25% of its tokens (W4).",
               "W2 summary vs full; W4 typed vs full", h3),
    Hypothesis("H4", "Structured handoffs",
               "A typed JSON handoff is no less accurate than an LLM-summary handoff and uses fewer tokens.",
               "W5, typed vs summary", h4),
    Hypothesis("H5", "Output-side IDs",
               "Answering with IDs instead of restating rows cuts output tokens >=5x and is at most 5 points less accurate "
               "(and lower end-to-end latency in the latency run).",
               "W1 id-list questions, ids vs prose output", h5),
    Hypothesis("H6", "Query-aware vs query-independent compression",
               "Query-aware pruning is more accurate than query-independent pruning at the same ratio; "
               "only the query-independent context can be prompt-cached.",
               "W3, lingua vs lingua_qi", h6),
    Hypothesis("H7", "Navigable index vs top-k retrieval",
               "On 3-hop questions, index + fetch beats top-8 BM25 retrieval by >=15 points, at the price of extra calls.",
               "W3 3-hop, toc vs rag:8", h7),
    Hypothesis("H8", "Cache-aware layout",
               "Putting the shared context in a cached prefix keeps accuracy (within 5 points) and halves cost per question "
               "on repeated questions over one corpus (and lowers TTFT in the latency run).",
               "W3, cache vs full", h8),
]


def evaluate(records: list[Rec]) -> list[dict[str, str]]:
    """Evaluate every hypothesis separately for each model that has a quality run
    (latency records of the same model are used where a test needs them)."""
    rows = []
    for model in sorted({r["model"] for r in records if r.get("mode") == "quality"}):
        rows += _evaluate_one([r for r in records if r["model"] == model], model)
    return rows


def _evaluate_one(records: list[Rec], model: str) -> list[dict[str, str]]:
    rows = []
    for h in HYPOTHESES:
        try:
            measured, verdict = h.test(records)
        except (ZeroDivisionError, KeyError, ValueError) as e:
            measured, verdict = f"error: {type(e).__name__}", "NO DATA"
        rows.append({"id": h.hid, "model": model, "title": h.title, "claim": h.claim, "needs": h.needs,
                     "measured": measured, "verdict": verdict})
    return rows
