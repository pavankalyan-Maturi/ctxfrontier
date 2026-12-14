"""Turn run logs into tables, plots, a leaderboard and hypothesis verdicts.

Everything in a report is computed from `outcomes.jsonl` + `run_meta.json`; no
number is typed by hand. If any run used the mock backend the report is stamped
MOCK on every page, because mock results test the harness, not models.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from .hypotheses import evaluate
from .metrics import frontier_area, ols_slope, pareto_front, quality_per_1k, quantile, wilson
from .runner import load_outcomes

MOCK_BANNER = ("> **MOCK BACKEND: these numbers test the harness only. They are NOT measurements of any model.**\n"
               "> Real results are pending the GitHub Actions run (see README).\n")


def load_runs(run_dirs: list[str | Path]) -> tuple[list[dict], list[dict]]:
    recs, metas = [], []
    for d in run_dirs:
        meta = json.loads((Path(d) / "run_meta.json").read_text())
        metas.append(meta)
        for r in load_outcomes(d):
            r["mode"], r["run"] = meta["mode"], meta["name"]
            recs.append(r)
    return recs, metas


def aggregate(recs: list[dict]) -> list[dict[str, Any]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in recs:
        groups[(r["run"], r["model"], r["mode"], r["workload"], r["params"].get("size"), r["strategy"])].append(r)
    rows = []
    for (run, model, mode, wl, size, strat), rs in sorted(groups.items(), key=lambda kv: tuple(map(str, kv[0]))):
        ok = [r for r in rs if not r.get("error")]
        n = len(rs)
        k = sum(r["correct"] for r in rs)          # errors count as wrong
        lo, hi = wilson(k, n)
        lat = [r["latency_s"] for r in ok if r["latency_s"] is not None]
        ttft = [r["ttft_s"] for r in ok if r["ttft_s"] is not None]
        slo = [r["params"].get("slo_ttft_s") for r in ok]
        in_tok = mean(r["input_tokens"] for r in ok) if ok else math.nan
        acc = k / n if n else math.nan
        rows.append({
            "run": run, "model": model, "mode": mode, "workload": wl, "size": size, "strategy": strat,
            "n": n, "errors": n - len(ok), "acc": acc, "ci_lo": lo, "ci_hi": hi,
            "in_tok": in_tok, "out_tok": mean(r["output_tokens"] for r in ok) if ok else math.nan,
            "calls": mean(r["n_calls"] for r in ok) if ok else math.nan,
            "cost": mean(r["cost_usd"] for r in ok) if ok else math.nan,
            "q_per_1k": quality_per_1k(acc, in_tok) if ok else math.nan,
            "lat_p50": quantile(lat, 0.5), "lat_p95": quantile(lat, 0.95),
            "ttft_p50": quantile(ttft, 0.5), "ttft_p95": quantile(ttft, 0.95),
            "slo_hit": (mean(1.0 if t <= s else 0.0 for t, s in zip(ttft, slo)) if ttft and all(slo) else None),
        })
    return rows


def frontiers(rows: list[dict]) -> dict[tuple, dict]:
    """Per (run, workload, size): Pareto front over (mean input tokens, accuracy)
    and its normalised area; per (run, workload, strategy): degradation slope."""
    out: dict[tuple, dict] = {}
    by = defaultdict(list)
    for r in rows:
        if not math.isnan(r["in_tok"]):
            by[(r["run"], r["workload"], r["size"])].append(r)
    for k, rs in by.items():
        pts = [(r["strategy"], r["in_tok"], r["acc"]) for r in rs]
        front = pareto_front(pts)
        xs = [p[1] for p in pts]
        out[k] = {"front": [p[0] for p in front], "area": frontier_area(front, min(xs), max(xs))}
    return out


def slopes(rows: list[dict]) -> dict[tuple, float | None]:
    by = defaultdict(list)
    for r in rows:
        by[(r["run"], r["workload"], r["strategy"])].append(r)
    return {k: ols_slope([math.log2(r["size"]) for r in rs], [r["acc"] for r in rs]) for k, rs in by.items()}


def _f(x, nd=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def md_table(rows: list[dict], fronts: dict) -> str:
    hdr = ("| workload | size | strategy | n | acc [95% CI] | in tok | out tok | calls | $/q | acc per 1k tok "
           "| p50 / p95 s | TTFT p50 | SLO hit | Pareto |\n|" + "---|" * 14 + "\n")
    lines = []
    for r in rows:
        on = r["strategy"] in fronts.get((r["run"], r["workload"], r["size"]), {}).get("front", [])
        lat = f"{_f(r['lat_p50'])} / {_f(r['lat_p95'])}" if r["lat_p50"] is not None else "-"
        lines.append(f"| {r['workload']} | {r['size']} | {r['strategy']} | {r['n']}{'*' if r['errors'] else ''} | "
                     f"{r['acc']:.2f} [{r['ci_lo']:.2f}, {r['ci_hi']:.2f}] | {_f(r['in_tok'], 0)} | "
                     f"{_f(r['out_tok'], 0)} | {_f(r['calls'], 1)} | {_f(r['cost'], 5)} | {_f(r['q_per_1k'], 3)} | "
                     f"{lat} | {_f(r['ttft_p50'])} | {_f(r['slo_hit'])} | {'yes' if on else ''} |")
    return hdr + "\n".join(lines) + "\n\n`*` some items errored (refusal, budget stop or failed call); they count as wrong.\n"


def leaderboard(rows: list[dict], fronts: dict, sl: dict) -> str:
    """One table per workload at its largest size: rank by accuracy, then by input tokens."""
    out = []
    for (run, wl) in sorted({(r["run"], r["workload"]) for r in rows if r["mode"] == "quality"}):
        rs = [r for r in rows if r["run"] == run and r["workload"] == wl]
        smax = max(r["size"] for r in rs)
        top = sorted([r for r in rs if r["size"] == smax], key=lambda r: (-r["acc"], r["in_tok"]))
        fr = fronts.get((run, wl, smax), {})
        out.append(f"### {wl} ({run}, size {smax}; frontier area {fr.get('area', 0):.2f})\n\n"
                   "| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |\n"
                   "|---|---|---|---|---|---|---|")
        for i, r in enumerate(top, 1):
            out.append(f"| {i} | {r['strategy']} | {r['acc']:.2f} | {_f(r['in_tok'], 0)} | {_f(r['q_per_1k'], 3)} | "
                       f"{_f(sl.get((run, wl, r['strategy'])), 3)} | {'yes' if r['strategy'] in fr.get('front', []) else ''} |")
        out.append("")
    return "\n".join(out)


def plots(rows: list[dict], out_dir: Path, mock: bool) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    files = []
    tag = " (MOCK: harness test, not model data)" if mock else ""
    for (run, wl) in sorted({(r["run"], r["workload"]) for r in rows}):
        rs = [r for r in rows if r["run"] == run and r["workload"] == wl]
        strategies = sorted({r["strategy"] for r in rs})
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
        smax = max(r["size"] for r in rs)
        for s in strategies:
            pts = sorted([r for r in rs if r["strategy"] == s], key=lambda r: r["size"])
            a2.plot([r["size"] for r in pts], [r["acc"] for r in pts], marker="o", label=s)
            last = [r for r in pts if r["size"] == smax]
            if last:
                a1.scatter([last[0]["in_tok"]], [last[0]["acc"]], s=36)
                a1.annotate(s, (last[0]["in_tok"], last[0]["acc"]), fontsize=7, xytext=(3, 3),
                            textcoords="offset points")
        front = pareto_front([(r["strategy"], r["in_tok"], r["acc"]) for r in rs if r["size"] == smax])
        a1.step([p[1] for p in front], [p[2] for p in front], where="post", linewidth=1)
        # log scale only when every plotted value is positive (a run stopped before any
        # answer has 0 tokens everywhere, which made matplotlib raise)
        xs1 = [r["in_tok"] for r in rs if r["size"] == smax]
        log1 = bool(xs1) and all(x and x > 0 for x in xs1)
        a1.set_xscale("log" if log1 else "linear")
        a1.set_xlabel("mean input tokens per question" + (" (log)" if log1 else ""))
        a1.set_ylabel("accuracy")
        a1.set_title(f"{wl}: Pareto frontier at size {smax}")
        a2.set_xscale("log" if all(r["size"] > 0 for r in rs) else "linear")
        a2.set_xlabel("context size")
        a2.set_title("accuracy vs size")
        a2.legend(fontsize=7)
        fig.suptitle(f"{run}{tag}", fontsize=9)
        fig.tight_layout()
        name = f"{run}_{wl}.png"
        fig.savefig(out_dir / name, dpi=120)
        plt.close(fig)
        files.append(name)
    return files


def build_report(run_dirs: list[str | Path], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    recs, metas = load_runs(run_dirs)
    mock = any(m["backend"] == "mock" for m in metas)
    rows = aggregate(recs)
    fronts = frontiers(rows)
    sl = slopes(rows)
    figs = plots(rows, out, mock)
    hyp = evaluate(recs)
    banner = MOCK_BANNER if mock else ""
    runs_md = "\n".join(f"- `{m['name']}`: model `{m['model']}`, backend `{m['backend']}`, mode `{m['mode']}`, "
                        f"{m['episodes']} episodes, cumulative spend on this ledger (simulated if mock) ${m['spent_total_usd']:.4f}"
                        f"{', STOPPED: ' + m['stopped'] if m.get('stopped') else ''}" for m in metas)
    hyp_md = ("| id | model | hypothesis | measured | verdict |\n|---|---|---|---|---|\n" +
              "\n".join(f"| {h['id']} | {h['model']} | {h['title']}: {h['claim']} | {h['measured']} | " +
                        (f"harness check only (mock would read {h['verdict']})" if mock else h['verdict']) + ' |' for h in hyp))
    report = (f"# CtxFrontier results\n\n{banner}\n## Runs\n\n{runs_md}\n\n## Hypotheses\n\n{hyp_md}\n\n"
              f"## Leaderboard\n\n{leaderboard(rows, fronts, sl)}\n## All cells\n\n" +
              "\n".join(f"### Run `{run}`\n\n{md_table([r for r in rows if r['run'] == run], fronts)}"
                        for run in sorted({r['run'] for r in rows})) +
              "\n## Figures\n\n" + "\n".join(f"![{f}]({f})" for f in figs) + "\n")
    (out / "report.md").write_text(report)
    (out / "leaderboard.md").write_text(f"# CtxFrontier leaderboard\n\n{banner}\n{leaderboard(rows, fronts, sl)}")
    (out / "summary.json").write_text(json.dumps({"mock": mock, "runs": metas, "cells": rows,
                                                  "hypotheses": hyp}, indent=1, default=str))
    return out / "report.md"
