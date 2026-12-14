"""Command line: `ctxfrontier plan|run|report|smoke`.

Real runs read the API key ONLY from the environment variable
BENCH_ANTHROPIC_KEY (see README). Nothing here prints, logs or stores it.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

AUTO_STOP = 4.50   # hard ceiling for the auto-stop; inputs above it are clamped


def _cfg(args):
    from .runner import RunConfig
    over = {"backend": args.backend, "out_dir": args.out, "cache_dir": args.cache}
    cfg = RunConfig.load(args.config, **over)
    cfg.stop_at = min(float(args.budget) if args.budget else cfg.stop_at, AUTO_STOP)
    return cfg


def _episodes(cfg, args):
    from .runner import build_episodes, trim_to_budget
    wls = set(args.workloads.split(",")) if args.workloads and args.workloads != "all" else None
    eps = build_episodes(cfg, wls)
    from .budget import CostTracker
    spent = CostTracker(cfg.stop_at, cfg.hard_cap, Path(cfg.cache_dir) / f"ledger-{cfg.backend}.jsonl").spent
    room = max(0.0, cfg.stop_at - spent)
    eps, info = trim_to_budget(cfg, eps, room)
    info.update({"already_spent_usd": round(spent, 4), "room_usd": round(room, 4), "stop_at": cfg.stop_at})
    return eps, info


def cmd_plan(args):
    cfg = _cfg(args)
    _, info = _episodes(cfg, args)
    print(json.dumps(info, indent=2))


def cmd_run(args):
    from .runner import Runner
    cfg = _cfg(args)
    eps, info = _episodes(cfg, args)
    print(json.dumps({"plan": info}, indent=2))
    if args.dry_run:
        return
    r = Runner(cfg)
    (r.out / "plan.json").write_text(json.dumps(info, indent=2))
    outs = r.run(eps)
    print(json.dumps({"outcomes": len(outs), "spent_total_usd": round(r.tracker.spent, 4),
                      "stopped": r.stopped, "out": str(r.out)}, indent=2))


def cmd_report(args):
    from .report import build_report
    p = build_report(args.run_dirs, args.out)
    print(p)


def cmd_smoke(args):
    """One tiny real call to check the key works. Prints no secrets."""
    from .backends import make_backend
    from .budget import CostTracker
    from .pricing import upper_bound_cost
    from .types import Request
    model = args.model
    tr = CostTracker(AUTO_STOP, 5.0, Path(args.cache) / "ledger-anthropic.jsonl")
    req = Request(system="Reply with one word.", messages=[{"role": "user", "content": "Say OK."}], max_tokens=16)
    ub = upper_bound_cost(model, 50, 16, batch=False)
    tr.reserve(ub)
    resp = make_backend("anthropic").complete(req, model, {"thinking": {"type": "disabled"}, "effort": "low"})
    tr.settle(ub, resp.cost_usd, "smoke")
    print(json.dumps({"ok": True, "model": resp.model, "text": resp.text[:20], "usage": resp.usage.__dict__,
                      "ttft_s": resp.ttft_s, "cost_usd": resp.cost_usd, "ledger_total_usd": round(tr.spent, 6)}))


def main(argv=None):
    p = argparse.ArgumentParser("ctxfrontier")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run"):
        s = sub.add_parser(name)
        s.add_argument("config")
        s.add_argument("--workloads", default="all", help="comma list, e.g. w1_tabular,w3_multihop")
        s.add_argument("--budget", type=float, help=f"auto-stop in USD (clamped to {AUTO_STOP})")
        s.add_argument("--backend", choices=["mock", "anthropic"])
        s.add_argument("--out")
        s.add_argument("--cache")
        if name == "run":
            s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("report")
    s.add_argument("run_dirs", nargs="+")
    s.add_argument("--out", default="results/report")
    s = sub.add_parser("smoke")
    s.add_argument("--model", default="claude-haiku-5-5")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    {"plan": cmd_plan, "run": cmd_run, "report": cmd_report, "smoke": cmd_smoke}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
