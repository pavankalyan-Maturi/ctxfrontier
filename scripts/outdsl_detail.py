"""Out-of-DSL H2 test: how the schema:open arm handled each question (free).

For every schema:open episode, read the cached model reply and classify it as a
forced QUERY (executed by the harness), an answer from the card, or CANNOT_ANSWER,
then score each group. Raw-CSV episodes are listed for comparison.

usage: python scripts/outdsl_detail.py CONFIG CACHE_DIR RUN_DIR
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from ctxfrontier.cache import DiskCache
from ctxfrontier.runner import RunConfig, build_episodes
from ctxfrontier.workloads import make_workload

cfg = RunConfig.load(sys.argv[1], cache_dir=sys.argv[2])
disk = DiskCache(Path(sys.argv[2]) / "responses")
outs = {(r["item_id"], r["strategy"]): r for r in
        (json.loads(l) for l in (Path(sys.argv[3]) / "outcomes.jsonl").read_text().splitlines() if l.strip())}
wl = make_workload("w1_tabular")
groups = defaultdict(list)
print("| strategy | type | question | gold | reply kind | final answer | correct |")
print("|---|---|---|---|---|---|---|")
for ep in build_episodes(cfg, {"w1_tabular"}):
    req = next(wl.episode(ep.item, ep.strategy))
    r = disk.get(req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode))
    o = outs.get((ep.item.item_id, ep.strategy))
    if r is None or o is None:
        continue
    t = r.text or ""
    if ep.strategy.startswith("schema"):
        kind = ("forced_query" if re.search(r"QUERY:\s*\{", t) else
                "cannot_answer" if "CANNOT_ANSWER" in t else
                "answer_from_card" if "ANSWER:" in t else "invalid")
    else:
        kind = "answer"
    groups[(ep.strategy, kind)].append(o["correct"])
    q = ep.item.question.split("?")[0][:70]
    print(f"| {ep.strategy} | {ep.item.params['qtype']} | {q}? | {ep.item.gold} | {kind} | {(o['answer'] or '')[:40]} | {o['correct']:.0f} |")
print("\n| strategy | reply kind | n | correct |")
print("|---|---|---|---|")
for (s, k), v in sorted(groups.items()):
    print(f"| {s} | {k} | {len(v)} | {sum(v):.0f} |")
