"""Check that every number in the results parts of the docs appears in results/real/.

Numbers are taken from: README "Results so far" and "Leaderboard", paper Abstract,
Introduction, Sections 4 (deviations), 5 (results) and 6 (limitations), Appendix B
(budget overrun), positioning "First results", launch post "Results". The
haystack is every number in results/real/*.md, */*.md and the ledger, plus their
roundings to 0, 1 and 2 decimals. Unmatched numbers are printed for a human to
check against results/real/TRACE.md (derived ratios, plan figures, code constants).

It also checks that every results/real path named in TRACE.md exists. Exits 1 on
any missing file or unmatched number (headings are skipped), so CI fails if a
results file is missing or a doc number has no source.

usage: python scripts/trace_check.py
"""
import sys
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
fail = 0
trace = R / "TRACE.md"
if not trace.exists():
    print("FAIL: results/real/TRACE.md is missing"); sys.exit(1)
for ref in sorted(set(re.findall(r"`([\w./*-]+)`", trace.read_text()))):
    if ref.startswith(("ctxfrontier/", "scripts/", "docs/", "paper/")):
        p = Path(ref)
    elif "/" in ref or ref.endswith((".md", ".jsonl")):
        p = R / ref
    else:
        continue
    if "*" in ref:
        ok = bool(list(R.glob(ref)))
    else:
        ok = p.exists()
    if not ok:
        print(f"FAIL: TRACE.md names {ref}, which does not exist"); fail = 1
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
            if abs(f) < 1:                       # percentage points, e.g. 0.433 -> 43
                hay.add(f"{round(abs(f) * 100):.0f}")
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
    "paper 1 introduction": section(paper, "# 1. Introduction", "# 2."),
    "paper 4 deviations": section(paper, "# 4. Deviations", "# 5."),
    "paper 5 results": section(paper, "# 5. Results", "# 6."),
    "paper 6 limitations": section(paper, "# 6. Limitations", "# 7."),
    "paper appendix B": section(paper, "# Appendix B", "# Appendix C"),
    "positioning first results": section(pos, "### First results", "## 4."),
    "launch post results": section(post, "## Results", "## Running it yourself"),
}
SKIP = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"}   # counts, section numbers, list items
# Pre-registered plan figures and thresholds that appear in the checked sections.
# They are not results, so they cannot be in results/real/; TRACE.md lists them.
PLAN = {"160": "H5 planned items (paper Appendix A.5)",
        "-5": "pre-registered non-inferiority margin in points (paper Appendix A.4)"}
XREF = re.compile(r"\b(?:Sections?|Appendix)\s+[A-Z]?\d+(?:\.\d+)*(?:\s*(?:,|and|to)\s*[A-Z]?\d+(?:\.\d+)*)*")
plan_used = set()
for name, txt in parts.items():
    if not txt:
        print(f"FAIL: section not found: {name}"); fail = 1
        continue
    txt = "\n".join(l for l in txt.splitlines() if not l.lstrip().startswith("#"))
    txt = XREF.sub("", txt)                      # cross-references such as "Section 5.1"
    miss = []
    for m in NUM.findall(txt):
        v = norm(m)
        if v in SKIP or v in hay or re.fullmatch(r"20\d\d", v):
            continue
        if v in PLAN:
            plan_used.add(f"{m} ({PLAN[v]})")
            continue
        miss.append(m)
    print(f"{name}: {len(NUM.findall(txt))} numbers, {len(miss)} not found in results/real: {sorted(set(miss))}")
    fail |= bool(miss)
if plan_used:
    print("plan figures, not results (listed in TRACE.md):", "; ".join(sorted(plan_used)))
print("TRACE CHECK", "FAILED" if fail else "PASSED")
sys.exit(fail)
