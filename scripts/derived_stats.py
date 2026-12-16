"""Derived statistics for the paper, computed only from files in results/real/.

Writes results/real/derived_stats.md with:
  1. Exact McNemar tests on paired correctness (H2 Haiku, H2 Sonnet, H5).
  2. A latency decomposition of the timed runs into time to first token (TTFT)
     and decode time (total minus TTFT), with a least-squares fit of total
     latency on output tokens.
  3. Cost per question per arm, from outcomes.jsonl, checked against the ledger.

No API calls. Standard library only.
usage: python scripts/derived_stats.py [results/real]
"""
import json
import random
import statistics as st
import sys
from collections import defaultdict
from math import comb
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else "results/real")


def rows(run, name="outcomes.jsonl"):
    return [json.loads(l) for l in (R / run / name).read_text().splitlines() if l.strip()]


def mcnemar(run, arm_of, key_of):
    pairs = defaultdict(dict)
    for r in rows(run):
        pairs[key_of(r)][arm_of(r)] = r["correct"]
    arms = sorted({a for p in pairs.values() for a in p})
    a, b = arms
    only_b = sum(1 for p in pairs.values() if p.get(b) == 1 and p.get(a) == 0)
    only_a = sum(1 for p in pairs.values() if p.get(a) == 1 and p.get(b) == 0)
    both = sum(1 for p in pairs.values() if p.get(a) == 1 and p.get(b) == 1)
    neither = sum(1 for p in pairs.values() if p.get(a) == 0 and p.get(b) == 0)
    n = only_a + only_b
    k = min(only_a, only_b)
    p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return dict(run=run, a=a, b=b, pairs=len(pairs), only_a=only_a, only_b=only_b,
                both=both, neither=neither, p=p)


def fmt_p(p):
    return f"{p:.2e}" if p < 0.001 else f"{p:.4f}"


def ols(x, y):
    mx, my = st.mean(x), st.mean(y)
    sxx = sum((xi - mx) ** 2 for xi in x)
    b = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sxx
    a = my - b * mx
    ss_tot = sum((yi - my) ** 2 for yi in y)
    ss_res = sum((yi - (a + b * xi)) ** 2 for xi, yi in zip(x, y))
    return a, b, 1 - ss_res / ss_tot


out = ["# Derived statistics (computed by scripts/derived_stats.py from results/real/)", ""]

# 1. McNemar
out += ["## 1. Exact McNemar tests on paired correctness", "",
        "Two-sided exact binomial test on the discordant pairs. Pairs are the same question asked to both arms.", "",
        "| run | arm A | arm B | pairs | both right | both wrong | only A right | only B right | exact p |",
        "|---|---|---|---|---|---|---|---|---|"]
tests = [
    mcnemar("h2_clean_haiku", lambda r: r["strategy"], lambda r: r["item_id"]),
    mcnemar("check_sonnet", lambda r: r["strategy"], lambda r: r["item_id"]),
    mcnemar("latency_haiku", lambda r: r["params"]["output_mode"],
            lambda r: r["item_id"][: -len(r["params"]["output_mode"]) - 1]),
]
for t in tests:
    out.append(f"| {t['run']} | {t['a']} | {t['b']} | {t['pairs']} | {t['both']} | {t['neither']} | "
               f"{t['only_a']} | {t['only_b']} | {fmt_p(t['p'])} |")
out.append("")

# 2. Latency decomposition
out += ["## 2. Latency decomposition of the timed runs", "",
        "Decode time = total latency minus TTFT, per call. Per-token decode = decode time / output tokens. "
        "Means over calls; one call per question in both runs.", "",
        "| run | arm | calls | output tok mean | TTFT mean s | decode mean s | total mean s | decode share of total | decode ms / output token (median) |",
        "|---|---|---|---|---|---|---|---|---|"]
fits = []
for run, arm_of in (("h2_latency_haiku", lambda c: c["strategy"]),
                    ("latency_haiku", lambda c: c["item_id"].rsplit("-", 1)[-1])):
    calls = [c for c in rows(run, "calls.jsonl") if c.get("ttft_s") is not None]
    by = defaultdict(list)
    for c in calls:
        by[arm_of(c)].append(c)
    means = {}
    for arm, cs in sorted(by.items()):
        ot = [c["usage"]["output_tokens"] for c in cs]
        tt = [c["ttft_s"] for c in cs]
        dec = [c["total_s"] - c["ttft_s"] for c in cs]
        tot = [c["total_s"] for c in cs]
        per_tok = [d / o * 1000 for d, o in zip(dec, ot) if o > 0]
        means[arm] = (st.mean(tt), st.mean(dec), st.mean(tot))
        out.append(f"| {run} | {arm} | {len(cs)} | {st.mean(ot):.0f} | {st.mean(tt):.3f} | {st.mean(dec):.3f} | "
                   f"{st.mean(tot):.3f} | {st.mean(dec) / st.mean(tot) * 100:.0f}% | {st.median(per_tok):.2f} |")
    (a1, (t1, d1, s1)), (a2, (t2, d2, s2)) = sorted(means.items())
    gap = s1 - s2
    out.append(f"| {run} | gap {a1} minus {a2} | | | {t1 - t2:+.3f} | {d1 - d2:+.3f} | {gap:+.3f} | "
               f"decode {((d1 - d2) / gap * 100) if gap else 0:.0f}% of the gap | |")
    x = [c["usage"]["output_tokens"] for c in calls]
    y = [c["total_s"] for c in calls]
    fits.append((run, len(calls), *ols(x, y)))
out += ["", "Least-squares fit of total latency on output tokens, over all timed calls of a run (both arms):", "",
        "| run | calls | intercept s | ms per output token | R² |", "|---|---|---|---|---|"]
for run, n, a, b, r2 in fits:
    out.append(f"| {run} | {n} | {a:.3f} | {b * 1000:.2f} | {r2:.2f} |")
out.append("")

# 3. Cost per question
ledger = defaultdict(float)
for l in (R / "ledger-anthropic.jsonl").read_text().splitlines():
    if l.strip():
        d = json.loads(l)
        ledger[d["phase"].split(":")[0]] += d["cost"]
out += ["## 3. Cost per question at list price (with Batch API discount where used)", "",
        "| run | arm | questions | total $ | $ per question | $ per 1,000 questions | $ per correct answer |", "|---|---|---|---|---|---|---|"]
for run in ("h2_clean_haiku", "check_sonnet", "h2_latency_haiku", "h2_outdsl_haiku", "latency_haiku"):
    by = defaultdict(list)
    for r in rows(run):
        arm = r["strategy"] if run != "latency_haiku" else r["params"]["output_mode"]
        by[arm].append(r)
    run_total = 0.0
    for arm, rs in sorted(by.items()):
        cost = sum(r["cost_usd"] for r in rs)
        run_total += cost
        right = sum(r["correct"] for r in rs)
        per_right = f"{cost / right:.6f}" if right else "n/a (0 correct)"
        out.append(f"| {run} | {arm} | {len(rs)} | {cost:.6f} | {cost / len(rs):.6f} | {cost / len(rs) * 1000:.2f} | {per_right} |")
    out.append(f"| {run} | all arms vs ledger | | {run_total:.6f} | ledger {ledger.get(run, 0):.6f} | | |")
out.append("")
# 4. H5 output-token ratio with a paired bootstrap interval
pairs = defaultdict(dict)
for r in rows("latency_haiku"):
    m = r["params"]["output_mode"]
    pairs[r["item_id"][: -len(m) - 1]][m] = r["output_tokens"]
keys = sorted(k for k, v in pairs.items() if "ids" in v and "prose" in v)
ratio = lambda ks: sum(pairs[k]["prose"] for k in ks) / sum(pairs[k]["ids"] for k in ks)
rng = random.Random(0)
boots = sorted(ratio([rng.choice(keys) for _ in keys]) for _ in range(2000))
out += ["## 4. H5 output-token ratio (prose over IDs, ratio of means)", "",
        f"Pairs: {len(keys)}. Ratio {ratio(keys):.2f}x, paired bootstrap 95% interval "
        f"[{boots[49]:.2f}, {boots[1949]:.2f}] (2,000 resamples over questions, seed 0). "
        f"Pre-registered threshold: 5x.", ""]
(R / "derived_stats.md").write_text("\n".join(out))
print("\n".join(out))
