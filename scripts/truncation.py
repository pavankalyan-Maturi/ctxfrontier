"""Re-score W1 answers from the cache with truncation counted separately (free).

For each W1 cell (strategy, size, output mode) of a replayed run: accuracy as
scored, how many answers stopped at max_tokens, accuracy on the answers that were
NOT cut off, and the output length of complete answers (to choose a cap).
Truncated answers are censored: we only know they needed MORE than the cap.

usage: python scripts/truncation.py CONFIG CACHE_DIR REPLAY_RUN_DIR
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from ctxfrontier.cache import DiskCache
from ctxfrontier.runner import RunConfig, build_episodes
from ctxfrontier.workloads import make_workload

cfg = RunConfig.load(sys.argv[1], cache_dir=sys.argv[2])
disk = DiskCache(Path(sys.argv[2]) / "responses")
recs = {(r["item_id"], r["strategy"]): r for r in
        (json.loads(l) for l in (Path(sys.argv[3]) / "outcomes.jsonl").read_text().splitlines() if l.strip())}
wl = make_workload("w1_tabular")
cells = defaultdict(list)
for ep in build_episodes(cfg, {"w1_tabular"}):
    req = next(wl.episode(ep.item, ep.strategy))
    r = disk.get(req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode))
    o = recs.get((ep.item.item_id, ep.strategy))
    if r is None or o is None:
        continue
    p = ep.item.params
    cells[(ep.strategy, p["size"], p.get("output_mode"))].append(
        {"ok": o["correct"], "trunc": r.stop_reason == "max_tokens", "out": r.usage.output_tokens, "cap": req.max_tokens})


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(f * len(xs)))] if xs else None


print("| strategy | size | output | n | cap | acc as scored | truncated | acc on non-truncated | complete-answer out tokens p50 / p95 / max |")
print("|---|---|---|---|---|---|---|---|---|")
for k in sorted(cells, key=lambda k: (k[2] or "", k[0], k[1])):
    rs = cells[k]
    full = [r for r in rs if not r["trunc"]]
    acc = sum(r["ok"] for r in rs) / len(rs)
    acc_ok = f"{sum(r['ok'] for r in full) / len(full):.2f} (n={len(full)})" if full else "-"
    outs = [r["out"] for r in full]
    print(f"| {k[0]} | {k[1]} | {k[2]} | {len(rs)} | {rs[0]['cap']} | {acc:.2f} | "
          f"{sum(r['trunc'] for r in rs)} ({100 * sum(r['trunc'] for r in rs) / len(rs):.0f}%) | {acc_ok} | "
          f"{q(outs, .5)} / {q(outs, .95)} / {max(outs) if outs else None} |")
