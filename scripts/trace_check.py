"""Check that every number in the results parts of the docs appears in results/real/.

Numbers are taken from: README "Results so far" and "Leaderboard", paper Abstract,
Sections 7.1-7.3 and 8, positioning "First results", launch post "Results". The
haystack is every number in results/real/*.md, */*.md and the ledger, plus their
roundings to 0, 1 and 2 decimals. Unmatched numbers are printed for a human to
check against results/real/TRACE.md (derived ratios, plan figures, code constants).

usage: python scripts/trace_check.py
"""
import json
import re
from pathlib import Path

NUM = re.compile(r"(?<![\w.])[+−-]?\d[\d,]*(?:\.\d+)?")


def norm(x: str) -> str:
    return x.replace(",", "").replace("−", "-").lstrip("+")


def section(text, start, stop):
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(stop, i + len(start)) if stop else -1
    return text[i: j if j > 0 else len(text)]


R = Path("results/real")
hay = set()
for p in list(R.glob("*.md")) + list(R.glob("*/*.md")):
    for m in NUM.findall(p.read_text()):
        v = norm(m)
        hay.add(v)
        try:
            f = float(v)
            for d in (0, 1, 2):
                hay.add(f"{round(f, d):.{d}f}")
                hay.add(f"{round(abs(f), d):.{d}f}")
        except ValueError:
            pass
total = sum(json.loads(l)["cost"] for l in (R / "ledger-anthropic.jsonl").read_text().splitlines() if l.strip())
for l in (R / "ledger-anthropic.jsonl").read_text().splitlines():
    if l.strip():
        c = json.loads(l)["cost"]
        for d in (2, 4, 6):
            hay.add(f"{c:.{d}f}")
for d in (2, 4, 6):
    hay.add(f"{total:.{d}f}")

readme = Path("README.md").read_text()
paper = Path("paper/ctxfrontier.md").read_text()
pos = Path("paper/positioning.md").read_text()
post = Path("docs/launch_post.md").read_text()
parts = {
    "README results": section(readme, "## Results so far", "## What is measured"),
    "paper abstract": section(paper, "# Abstract", "# 1. Introduction"),
    "paper 7.1-7.3": section(paper, "## 7.1", "## 7.4"),
    "paper 8": section(paper, "# 8. Limitations", "# 9."),
    "positioning first results": section(pos, "### First results", "## 4."),
    "launch post results": section(post, "## Results", "## Running it yourself"),
}
SKIP = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}   # counts, section numbers, list items
for name, txt in parts.items():
    miss = []
    for m in NUM.findall(txt):
        v = norm(m)
        if v in SKIP or v in hay or re.fullmatch(r"20\d\d", v):
            continue
        miss.append(m)
    print(f"{name}: {len(NUM.findall(txt))} numbers, {len(miss)} not found in results/real: {sorted(set(miss))}")
