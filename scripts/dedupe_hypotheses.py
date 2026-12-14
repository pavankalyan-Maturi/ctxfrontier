"""Re-evaluate the hypotheses after collapsing items that send the identical prompt.

Some W1 cells draw the same question several times (e.g. 400 nominal items at
2,000 rows are 199 distinct prompts). Counting duplicates as independent items
narrows the bootstrap CIs. This keeps one record per distinct first-round
prompt (per strategy and output mode; for H5's paired ids/prose arms, per
distinct ids-arm prompt) and prints the hypothesis table again.

usage: python scripts/dedupe_hypotheses.py CONFIG RUN_DIR
"""
import json
import sys
from collections import Counter
from pathlib import Path

from ctxfrontier.hypotheses import evaluate
from ctxfrontier.runner import RunConfig, build_episodes
from ctxfrontier.workloads import make_workload

cfg = RunConfig.load(sys.argv[1])
run = Path(sys.argv[2])
meta = json.loads((run / "run_meta.json").read_text())
prompt_of = {}
for ep in build_episodes(cfg):
    req = next(make_workload(ep.item.workload).episode(ep.item, ep.strategy))
    prompt_of[(ep.item.item_id, ep.strategy)] = req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode)

recs = [json.loads(l) for l in (run / "outcomes.jsonl").read_text().splitlines() if l.strip()]
for r in recs:
    r["mode"] = meta["mode"]
pair = lambda r: r["item_id"].rsplit("-", 1)[0]
ids_prompt = {pair(r): prompt_of[(r["item_id"], r["strategy"])] for r in recs
              if r["params"].get("output_mode") == "ids"}
seen, kept = set(), []
for r in recs:
    om = r["params"].get("output_mode")
    if om in ("ids", "prose"):
        k = ("h5", r["strategy"], om, ids_prompt.get(pair(r)))
    else:
        k = ("item", r["strategy"], om, prompt_of[(r["item_id"], r["strategy"])])
    if k in seen:
        continue
    seen.add(k)
    kept.append(r)

def n_items(rs, **p):
    return Counter((r["strategy"], r["params"].get("size"), r["params"].get("output_mode")) for r in rs
                   if r["workload"] == "w1_tabular" and not r["error"])

before, after = n_items(recs), n_items(kept)
print("| w1 cell (strategy, size, output mode) | items | distinct prompts |\n|---|---|---|")
for k in sorted(before, key=str):
    print(f"| {k} | {before[k]} | {after.get(k, 0)} |")
print("\n| id | measured (distinct prompts only) | verdict |\n|---|---|---|")
for row in evaluate(kept):
    print(f"| {row['id']} | {row['measured']} | {row['verdict']} |")
