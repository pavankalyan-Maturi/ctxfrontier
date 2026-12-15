"""Per-cell metrics for finished runs (free, reads results only).

For every (strategy, size, output_mode) cell of each run dir: n, accuracy with a
Wilson 95% CI, truncation rate (any call of the episode stopped at max_tokens),
the cap used, input and output tokens per episode (mean, p50), and, for latency
runs, TTFT and total latency (p50, p95). When a run has exactly two arms on the
same items it also prints the paired difference with a 95% bootstrap CI.

usage: python scripts/cell_metrics.py RUN_DIR [RUN_DIR ...]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

from ctxfrontier.metrics import bootstrap_diff, quantile, wilson


def load(p):
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def f(x, nd=0):
    return "-" if x is None else f"{x:.{nd}f}"


for d in map(Path, sys.argv[1:]):
    meta = json.loads((d / "run_meta.json").read_text())
    outs = load(d / "outcomes.jsonl")
    calls = defaultdict(list)
    for c in load(d / "calls.jsonl"):
        calls[(c["item_id"], c["strategy"], c["repeat"])].append(c)
    print(f"\n## {meta['name']} ({meta['model']}, mode {meta['mode']}, {len(outs)} episodes, stopped={meta['stopped']})\n")
    print("| strategy | rows | output | n | errors | abstained / invalid | acc [95% CI] | truncated | out cap | input tok mean / p50 | output tok mean / p50 | TTFT p50 / p95 s | latency p50 / p95 s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    cells = defaultdict(list)
    for o in outs:
        p = o["params"]
        cells[(o["strategy"], p.get("size"), p.get("output_mode"))].append(o)
    for k in sorted(cells, key=lambda k: (k[2] or "", k[1] or 0, k[0])):
        rs = cells[k]
        n = len(rs)
        acc = sum(r["correct"] for r in rs)
        lo, hi = wilson(acc, n)
        tr = sum(any(c["stop_reason"] == "max_tokens" for c in calls[(r["item_id"], r["strategy"], r["repeat"])]) for r in rs)
        cap = rs[0]["params"].get("equal_cap") or rs[0]["params"].get("max_tokens")
        inp, out = [r["input_tokens"] for r in rs], [r["output_tokens"] for r in rs]
        tt = [r["ttft_s"] for r in rs if r.get("ttft_s") is not None]
        la = [r["latency_s"] for r in rs if r.get("latency_s") is not None and meta["mode"] == "latency"]
        print(f"| {k[0]} | {k[1]} | {k[2]} | {n} | {sum(bool(r['error']) for r in rs)} | {sum('CANNOT_ANSWER' in (r['answer'] or '') for r in rs)} / {sum('INVALID_QUERY' in (r['answer'] or '') for r in rs)} | {acc / n:.2f} [{lo:.2f}, {hi:.2f}] | "
              f"{tr}/{n} ({100 * tr / n:.0f}%) | {cap} | {mean(inp):,.0f} / {quantile(inp, .5):,.0f} | "
              f"{mean(out):,.0f} / {quantile(out, .5):,.0f} | "
              f"{f(quantile(tt, .5), 2) if tt else '-'} / {f(quantile(tt, .95), 2) if tt else '-'} | "
              f"{f(quantile(la, .5), 2) if la else '-'} / {f(quantile(la, .95), 2) if la else '-'} |")
    kinds = defaultdict(list)
    for o in outs:
        if o["params"].get("output_mode") == "plain":
            kinds[(o["strategy"], o["params"].get("size"), o["params"].get("qtype"))].append(o["correct"])
    if kinds:
        print("\nBy question type (plain-answer cells):\n")
        print("| strategy | rows | question type | correct / n | acc [95% CI] |")
        print("|---|---|---|---|---|")
        groups = defaultdict(list)
        for (st, size, qt), v in kinds.items():
            groups[(st, size, qt)] = v
            if qt in ("count", "sum", "argmax"):
                groups[(st, size, "count+sum+argmax")] += v
        order = ["lookup", "count", "sum", "argmax", "count+sum+argmax", "median", "ratio", "either", "outlier"]
        for k in sorted(groups, key=lambda k: (k[1] or 0, k[0], order.index(k[2]) if k[2] in order else 9)):
            v = groups[k]
            lo, hi = wilson(sum(v), len(v))
            print(f"| {k[0]} | {k[1]} | {k[2]} | {sum(v):.0f} / {len(v)} | {sum(v) / len(v):.2f} [{lo:.2f}, {hi:.2f}] |")
    arms = defaultdict(dict)
    for (s, size, m), rs in cells.items():
        # H5 pairs share a stem: w1-test-200-0-ids / w1-test-200-0-prose
        arms[size][(s, m)] = {r["item_id"].removesuffix(f"-{m}"): r for r in rs}
    for size, a in arms.items():
        if len(a) != 2:
            continue
        (ka, A), (kb, B) = sorted(a.items(), key=lambda kv: str(kv[0]), reverse=True)
        ids = sorted(set(A) & set(B))
        if not ids:
            continue
        for key in ("correct", "input_tokens", "output_tokens", "latency_s", "ttft_s"):
            xa, xb = [A[i].get(key) for i in ids], [B[i].get(key) for i in ids]
            if any(x is None for x in xa + xb) or (key in ("latency_s", "ttft_s") and meta["mode"] != "latency"):
                continue
            est, lo, hi = bootstrap_diff([float(x) for x in xa], [float(x) for x in xb])
            ratio = mean(xa) / mean(xb) if mean(xb) else float("nan")
            print(f"- paired {ka} minus {kb} @ {size} rows, {key}: {est:+.3f} [{lo:+.3f}, {hi:+.3f}] (n={len(ids)} items; ratio of means {ratio:.2f}x)")
