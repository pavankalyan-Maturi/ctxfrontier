"""Estimated (chars / 3) vs actual tokens for a run, from the response cache.

Free: reads cached responses only. For every distinct request a config's
episodes send in their first round (the only round whose prompts are known
before the model answers), it joins the planner's estimate with the `usage`
block the API returned, and groups by workload x strategy x size.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .cache import DiskCache
from .runner import RunConfig, build_episodes
from .workloads import make_workload

LONG = 100_000


def data_type(workload: str, strategy: str) -> str:
    if workload == "w1_tabular":
        return {"full:csv": "csv", "full:json": "json", "schema": "schema card"}.get(
            strategy, "csv rows (" + strategy.split(":")[0] + ")")
    return "text"


def first_round(cfg: RunConfig):
    """Yield (key, episode, request) for each distinct first-round request."""
    seen = set()
    for ep in build_episodes(cfg):
        req = next(make_workload(ep.item.workload).episode(ep.item, ep.strategy))
        req.meta["repeat"] = ep.repeat
        k = req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode)
        if k in seen:
            continue
        seen.add(k)
        yield k, ep, req


def analyze(config: str, cache_dir: str) -> dict:
    cfg = RunConfig.load(config, cache_dir=cache_dir)
    disk = DiskCache(Path(cache_dir) / "responses")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    rows = []
    for k, ep, req in first_round(cfg):
        r = disk.get(k)
        rec = {"workload": ep.item.workload, "strategy": ep.strategy, "size": ep.item.params.get("size"),
               "dtype": data_type(ep.item.workload, ep.strategy), "est_in": req.approx_input_tokens(),
               "chars": len(req.prompt_text()), "cached": r is not None}
        if r is not None:
            rec.update(act_in=r.usage.total_input, act_out=r.usage.output_tokens, cost=r.cost_usd,
                       over=r.usage.total_input > LONG)
        rows.append(rec)
        groups[(rec["workload"], rec["strategy"], rec["size"])].append(rec)
    done = [r for r in rows if r["cached"]]
    total = sum(r["cost"] for r in done)
    over = [r for r in done if r["over"]]
    by_type: dict[str, list] = defaultdict(list)
    for r in done:
        by_type[r["dtype"]].append(r)
    return {
        "model": cfg.model, "distinct_first_round": len(rows), "cached": len(done), "total_cost": total,
        "over_100k": len(over), "over_100k_cost": sum(r["cost"] for r in over),
        "groups": [{"workload": w, "strategy": s, "size": z, "n": len(rs),
                    "cached": sum(r["cached"] for r in rs),
                    "est_in_mean": mean(r["est_in"] for r in rs),
                    "act_in_mean": mean(r["act_in"] for r in rs if r["cached"]) if any(r["cached"] for r in rs) else None,
                    "act_in_max": max((r["act_in"] for r in rs if r["cached"]), default=None),
                    "act_out_mean": mean(r["act_out"] for r in rs if r["cached"]) if any(r["cached"] for r in rs) else None,
                    "over_100k": sum(r.get("over", False) for r in rs),
                    "cost": sum(r.get("cost", 0.0) for r in rs)}
                   for (w, s, z), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0))],
        "by_type": {t: {"n": len(rs), "chars_per_token": sum(r["chars"] for r in rs) / max(1, sum(r["act_in"] for r in rs)),
                        "actual_over_estimate": sum(r["act_in"] for r in rs) / max(1, sum(r["est_in"] for r in rs)),
                        "cost": sum(r["cost"] for r in rs)} for t, rs in sorted(by_type.items())},
    }


def to_markdown(a: dict) -> str:
    L = [f"## Token audit ({a['model']}): {a['cached']}/{a['distinct_first_round']} first-round requests cached",
         "", f"Total cost of cached responses: ${a['total_cost']:.4f}",
         f"Calls over 100K input tokens: {a['over_100k']} costing ${a['over_100k_cost']:.4f} "
         f"({100 * a['over_100k_cost'] / max(a['total_cost'], 1e-12):.1f}% of the total)", "",
         "### Estimated (chars/3) vs actual, by data type", "",
         "| data type | calls | chars per actual token | actual / estimate | cost $ |", "|---|---|---|---|---|"]
    for t, d in a["by_type"].items():
        L.append(f"| {t} | {d['n']} | {d['chars_per_token']:.2f} | {d['actual_over_estimate']:.2f}x | {d['cost']:.4f} |")
    L += ["", "### Per workload x strategy x size (first-round requests)", "",
          "| workload | strategy | size | calls (cached) | est in (mean) | actual in (mean / max) | actual out (mean) | >100K | cost $ |",
          "|---|---|---|---|---|---|---|---|---|"]
    f = lambda v: "-" if v is None else f"{v:,.0f}"
    for g in a["groups"]:
        L.append(f"| {g['workload']} | {g['strategy']} | {g['size']} | {g['n']} ({g['cached']}) | {f(g['est_in_mean'])} | "
                 f"{f(g['act_in_mean'])} / {f(g['act_in_max'])} | {f(g['act_out_mean'])} | {g['over_100k']} | {g['cost']:.4f} |")
    return "\n".join(L) + "\n"
