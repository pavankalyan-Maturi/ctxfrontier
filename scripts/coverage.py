"""Print which (workload, strategy, size) cells a run directory actually answered."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

recs = [json.loads(l) for l in (Path(sys.argv[1]) / "outcomes.jsonl").read_text().splitlines() if l.strip()]
cells = defaultdict(Counter)
for r in recs:
    p = r["params"]
    key = (r["workload"], r["strategy"], p.get("size"), p.get("output_mode", ""))
    cells[key]["answered" if not r["error"] else r["error"]] += 1
print("| workload | strategy | size | output mode | answered | not run | other errors | accuracy (answered) |")
print("|---|---|---|---|---|---|---|---|")
for k in sorted(cells, key=lambda k: (k[0], k[1], k[2] or 0, k[3])):
    c = cells[k]
    acc = [r["correct"] for r in recs if not r["error"] and (r["workload"], r["strategy"], r["params"].get("size"),
                                                              r["params"].get("output_mode", "")) == k]
    other = sum(v for e, v in c.items() if e not in ("answered", "not_run"))
    a = f"{sum(acc) / len(acc):.3f}" if acc else "-"
    print(f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {c['answered']} | {c['not_run']} | {other} | {a} |")
print(f"\nTOTAL episodes {len(recs)}, answered {sum(not r['error'] for r in recs)}")
