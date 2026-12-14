"""Compare two strategies item by item from cached responses (free, no API calls).

For each item of a W1 cell: are the two arms' prompts and cache keys different,
are the model's answers different, and which arm is right, by question type.

usage: python scripts/compare_arms.py CONFIG CACHE_DIR ARM_A ARM_B SIZE [SIZE ...]
"""
import hashlib
import sys
from collections import Counter, defaultdict
from pathlib import Path

from ctxfrontier.cache import DiskCache
from ctxfrontier.runner import RunConfig, build_episodes
from ctxfrontier.store import extract_answer
from ctxfrontier.workloads import make_workload

cfg = RunConfig.load(sys.argv[1], cache_dir=sys.argv[2])
disk = DiskCache(Path(sys.argv[2]) / "responses")
arm_a, arm_b, sizes = sys.argv[3], sys.argv[4], [int(x) for x in sys.argv[5:]]
wl = make_workload("w1_tabular")
by = defaultdict(dict)
for ep in build_episodes(cfg, {"w1_tabular"}):
    p = ep.item.params
    if p.get("size") not in sizes or p.get("output_mode") != "plain" or ep.strategy not in (arm_a, arm_b):
        continue
    req = next(wl.episode(ep.item, ep.strategy))
    k = req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode)
    r = disk.get(k)
    ans = extract_answer(r.text) if r else None
    by[(p["size"], ep.item.item_id)][ep.strategy] = {
        "key": k, "prompt": hashlib.sha256(req.prompt_text().encode()).hexdigest(), "ans": ans,
        "ok": wl.score(ans, ep.item.gold) if r else None, "stop": r.stop_reason if r else None, "kind": p["qtype"], "gold": ep.item.gold}

for size in sizes:
    rows = [v for (s, _), v in by.items() if s == size and arm_a in v and arm_b in v]
    same_key = sum(v[arm_a]["key"] == v[arm_b]["key"] for v in rows)
    same_prompt = sum(v[arm_a]["prompt"] == v[arm_b]["prompt"] for v in rows)
    same_ans = sum(v[arm_a]["ans"] == v[arm_b]["ans"] for v in rows)
    agree = Counter((v[arm_a]["ok"], v[arm_b]["ok"]) for v in rows)
    print(f"\n### {arm_a} vs {arm_b} at {size} rows: {len(rows)} items")
    print(f"- shared cache keys: {same_key}; identical prompts: {same_prompt}; identical extracted answers: {same_ans}")
    print(f"- (A correct, B correct) counts: {dict(agree)}")
    for arm in (arm_a, arm_b):
        st = Counter(v[arm]["stop"] for v in rows)
        wrong_trunc = sum(1 for v in rows if v[arm]["stop"] == "max_tokens" and not v[arm]["ok"])
        print(f"- {arm} stop reasons: {dict(st)}; wrong AND cut off at max_tokens: {wrong_trunc}")
    print("| question type | n | acc A | acc B | identical answers |\n|---|---|---|---|---|")
    kinds = sorted({v[arm_a]["kind"] for v in rows})
    for kd in kinds:
        rs = [v for v in rows if v[arm_a]["kind"] == kd]
        acc = lambda arm: sum(v[arm]["ok"] or 0 for v in rs) / len(rs)
        print(f"| {kd} | {len(rs)} | {acc(arm_a):.2f} | {acc(arm_b):.2f} | {sum(v[arm_a]['ans'] == v[arm_b]['ans'] for v in rs)} |")
    for v in [v for v in rows if v[arm_a]["ans"] != v[arm_b]["ans"]][:6]:
        print(f"  differs: kind={v[arm_a]['kind']} gold={v[arm_a]['gold']!r} A={v[arm_a]['ans']!r} B={v[arm_b]['ans']!r}")
