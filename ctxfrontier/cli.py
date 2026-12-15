"""Command line: `ctxfrontier plan|run|report|smoke|ledger-guard|ledger-show|resume-batches`.

Real runs read the API key ONLY from the environment variable
BENCH_ANTHROPIC_KEY (see README). Nothing here prints, logs or stores it.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

AUTO_STOP = 6.900215  # hard ceiling for the auto-stop; inputs above it are clamped.
                      # 2026-12-15, owner: set to the ledger total after the last run, so any
                      # paid request (reservation > $0) is refused. Was 4.50, then 7.16.
HARD_CAP = 6.900215   # absolute cap; equal to the stop


def _cfg(args):
    from .runner import RunConfig
    over = {"backend": args.backend, "out_dir": args.out, "cache_dir": args.cache}
    cfg = RunConfig.load(args.config, **over)
    cfg.stop_at = min(float(args.budget) if args.budget else cfg.stop_at, AUTO_STOP)
    cfg.hard_cap = HARD_CAP
    return cfg


def _counter(cfg, args):
    """count_tokens-backed counter (free endpoint, never generates). Requests whose
    response is already cached count as 0 tokens: they will not be sent again."""
    if not getattr(args, "count_tokens", False):
        return None
    from .backends import make_backend
    from .cache import DiskCache, TokenCounts
    be = make_backend(cfg.backend, **({"count_only": True} if cfg.backend == "anthropic" else {}))
    root = Path(cfg.cache_dir)
    counts, disk = TokenCounts(root / "token_counts" / cfg.model), DiskCache(root / "responses")
    stats = {"counted": 0, "from_cache": 0, "already_answered": 0}

    memo: dict[str, int | None] = {}

    def count(ep, req):
        req.meta["repeat"] = ep.repeat
        k = req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode)
        if k in memo:
            return memo[k]
        if disk.get(k) is not None:
            stats["already_answered"] += 1
            memo[k] = None                       # already paid for: will not be sent again
            return None
        n = counts.get(k)
        if n is None:
            n = be.count_tokens(req, cfg.model, cfg.profile)
            counts.put(k, n)
            stats["counted"] += 1
        else:
            stats["from_cache"] += 1
        memo[k] = n
        return n
    count.stats = stats
    return count


def _episodes(cfg, args):
    from .runner import build_episodes, trim_to_budget
    wls = set(args.workloads.split(",")) if args.workloads and args.workloads != "all" else None
    eps = build_episodes(cfg, wls)
    if getattr(args, "cells", None):
        want = [c.split("@") for c in args.cells.split(",")]          # strategy@size[@output_mode]
        def ok(e):
            p = e.item.params
            return any(e.strategy == w[0] and str(p.get("size")) == w[1]
                       and (len(w) < 3 or p.get("output_mode") == w[2]) for w in want)
        eps = [e for e in eps if ok(e)]
    from .budget import CostTracker
    spent = CostTracker(cfg.stop_at, cfg.hard_cap, Path(cfg.cache_dir) / f"ledger-{cfg.backend}.jsonl").spent
    room = max(0.0, cfg.stop_at - spent)
    if getattr(args, "ignore_spent", False):          # plan only: show the full cost, trim nothing
        room = float("inf")
    counter = _counter(cfg, args)
    disk = None
    if counter is not None:
        from .cache import DiskCache
        disk = DiskCache(Path(cfg.cache_dir) / "responses")
    eps, info = trim_to_budget(cfg, eps, room, counter, disk)
    info.update({"already_spent_usd": round(spent, 4), "room_usd": round(min(room, 1e9), 4), "stop_at": cfg.stop_at})
    if counter is not None:
        info["token_counts"] = counter.stats
        info["note"] = ("episodes are replayed through cached answers for free; the next unanswered request of each is priced from exact count_tokens; "
                        "later rounds depend on model answers and are estimated at chars/3 x LATER_ROUND_SAFETY")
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
    r = Runner(cfg, batch_deadline_min=args.batch_deadline_min)
    (r.out / "plan.json").write_text(json.dumps(info, indent=2))
    outs = r.run(eps)
    print(json.dumps({"outcomes": len(outs), "spent_total_usd": round(r.tracker.spent, 4),
                      "stopped": r.stopped, "out": str(r.out)}, indent=2))
    if r.stopped and r.stopped.startswith("batch_pending"):
        print(f"::error::{r.stopped}. Collect it with the resume_batches workflow; do NOT re-submit.")
        return 3
    return 0


def _ledger_path(cache: str, backend: str = "anthropic") -> Path:
    return Path(cache) / f"ledger-{backend}.jsonl"


def cmd_ledger_guard(args):
    """Fail closed before any paid phase if no spend ledger was restored.

    actions/cache can miss (eviction after 7 days unused, a new branch, a failed
    save). Without the ledger the auto-stop would restart from $0, so a
    paid run is refused unless the caller states the prior spend explicitly."""
    from .budget import CostTracker
    led = _ledger_path(args.cache)
    prior = (args.prior_spend or "").strip()
    if led.exists():
        t = CostTracker(AUTO_STOP, HARD_CAP, led)
        print(f"ledger restored: {led} total ${t.spent:.6f}")
        if prior:
            print(f"::notice::ledger found, so prior_spend_usd={prior} is ignored (no double count)")
        return 0
    if not prior:
        print(f"::error::No spend ledger was restored ({led} missing). Refusing paid calls: re-run with "
              "the workflow input prior_spend_usd set to your Console spend so far (0 if none).")
        return 1
    v = float(prior)
    if not 0 <= v <= 5.0:
        print("::error::prior_spend_usd must be between 0 and 5.0")
        return 1
    t = CostTracker(AUTO_STOP, HARD_CAP, led)
    t.record("prior_spend_seed", v, "seeded from workflow input prior_spend_usd on a ledger cache miss")
    print(f"::warning::ledger cache miss; seeded new ledger with prior spend ${v:.6f}")
    return 0


def cmd_ledger_show(args):
    """Print every ledger cost line, the batch IDs and the total. No secrets."""
    from .batches import BatchRegistry
    led = _ledger_path(args.cache)
    if not led.exists():
        print(f"no ledger at {led}")
        return 0
    total = 0.0
    print("phase | cost_usd | note")
    for line in led.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        total += rec["cost"]
        print(f"{rec['phase']} | {rec['cost']:.6f} | {rec.get('note', '')}")
    print(f"LEDGER TOTAL ${total:.6f}")
    reg = BatchRegistry(Path(args.cache) / "batches-anthropic.jsonl")
    for bid, rec in reg.submitted.items():
        st = f"settled ${reg.settled[bid]:.6f}" if reg.is_settled(bid) else "NOT SETTLED"
        print(f"batch {bid} n={len(rec['keys'])} model={rec['model']} phase={rec['phase']} {st}")
    return 0


def cmd_token_audit(args):
    """Estimated vs actual tokens from the response cache. Makes no API call."""
    from .tokenstats import analyze, to_markdown
    a = analyze(args.config, args.cache)
    md = to_markdown(a)
    print(md)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(md)
        Path(args.out).with_suffix(".json").write_text(json.dumps(a, indent=1))
    return 0


def cmd_resume_batches(args):
    """Collect results of already-submitted batches. Never submits a batch."""
    import time
    from .backends import make_backend
    from .batches import BatchPending, BatchRegistry
    from .budget import CostTracker
    from .cache import DiskCache
    cache_root = Path(args.cache)
    tr = CostTracker(AUTO_STOP, HARD_CAP, _ledger_path(args.cache))
    reg = BatchRegistry(cache_root / "batches-anthropic.jsonl", tracker=tr)
    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    unknown = [b for b in ids if reg.get(b) is None]
    if unknown:
        print(f"::error::batch IDs not in the registry (cannot map results): {unknown}")
        return 2
    disk = DiskCache(cache_root / "responses")
    be = make_backend("anthropic")
    deadline = time.monotonic() + args.deadline_min * 60 if args.deadline_min else None
    pending = []
    for bid in ids:
        rec = reg.get(bid)
        try:
            res = be.collect(bid, rec["keys"], rec["model"], deadline)
        except BatchPending as e:
            print(f"::warning::{e}")
            pending.append(bid)
            continue
        for k, r in res.items():
            disk.put(k, r)
        actual = sum(r.cost_usd for r in res.values())
        if reg.is_settled(bid):
            print(f"batch {bid}: {len(res)}/{len(rec['keys'])} results cached; already settled, not counted again")
        else:
            tr.settle(0.0, actual, phase=f"resume:{rec['phase']}", note=f"batch {bid}: {len(res)}/{len(rec['keys'])} ok")
            reg.record_settled(bid, actual)
            print(f"batch {bid}: {len(res)}/{len(rec['keys'])} results cached, cost ${actual:.6f}")
    print(f"ledger total ${tr.spent:.6f}")
    return 3 if pending else 0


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
    tr = CostTracker(AUTO_STOP, HARD_CAP, Path(args.cache) / "ledger-anthropic.jsonl")
    req = Request(system="Reply with one word.", messages=[{"role": "user", "content": "Say OK."}], max_tokens=16)
    ub = upper_bound_cost(model, 50, 16, batch=False)
    tr.reserve(ub)
    resp = make_backend("anthropic").complete(req, model, {"thinking": {"type": "disabled"}, "effort": "low"})
    tr.settle(ub, resp.cost_usd, "smoke")
    print(json.dumps({"ok": True, "model": resp.model, "text": resp.text[:20], "usage": resp.usage.__dict__,
                      "ttft_s": resp.ttft_s, "cost_usd": resp.cost_usd, "ledger_total_usd": round(tr.spent, 6)}))


def cmd_mark_settled(args) -> int:
    """Record a batch as settled in the registry WITHOUT touching the spend ledger.
    For a batch whose cost is already in the ledger but whose settle event was never
    written (main_haiku, 2026-12-14). The cost is read from the ledger, not typed in."""
    import json
    from .batches import BatchRegistry
    cache = Path(args.cache)
    reg = BatchRegistry(cache / "batches-anthropic.jsonl")
    bid = args.batch_id
    if bid not in reg.submitted:
        print(f"::error::{bid} is not in the registry"); return 1
    if reg.is_settled(bid):
        print(f"{bid} already settled ${reg.settled[bid]:.6f}; nothing to do"); return 0
    cost = 0.0
    for line in (cache / "ledger-anthropic.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("phase") != "batch_submitted" and bid in (r.get("note") or ""):
                cost += r["cost"]
    if cost <= 0:
        print(f"::error::no ledger cost found for {bid}; refusing"); return 1
    reg.record_settled(bid, cost, note=args.note)
    print(f"{bid} marked settled ${cost:.6f} (from the ledger; ledger unchanged). note: {args.note}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser("ctxfrontier")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run"):
        s = sub.add_parser(name)
        s.add_argument("config")
        s.add_argument("--workloads", default="all", help="comma list, e.g. w1_tabular,w3_multihop")
        s.add_argument("--budget", type=float, help=f"auto-stop in USD (clamped to {AUTO_STOP})")
        s.add_argument("--backend", choices=["mock", "anthropic", "replay"])
        s.add_argument("--out")
        s.add_argument("--cache")
        s.add_argument("--count-tokens", action="store_true",
                       help="price first-round prompts with the free count_tokens endpoint")
        s.add_argument("--cells", help="only these cells: strategy@size[@output_mode], comma list")
        if name == "plan":
            s.add_argument("--ignore-spent", action="store_true",
                           help="price everything without trimming to the remaining budget (planning only)")
        if name == "run":
            s.add_argument("--dry-run", action="store_true")
            s.add_argument("--batch-deadline-min", type=float,
                           help="stop waiting on batches after this many minutes (IDs are kept for resume)")
    s = sub.add_parser("report")
    s.add_argument("run_dirs", nargs="+")
    s.add_argument("--out", default="results/report")
    s = sub.add_parser("smoke")
    s.add_argument("--model", default="claude-haiku-5-5")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    s = sub.add_parser("ledger-guard")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    s.add_argument("--prior-spend", default="")
    s = sub.add_parser("ledger-show")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    s = sub.add_parser("token-audit")
    s.add_argument("config")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    s.add_argument("--out")
    s = sub.add_parser("resume-batches")
    s.add_argument("--ids", required=True, help="comma list of msgbatch_... IDs")
    s.add_argument("--cache", default=".cache/ctxfrontier")
    s.add_argument("--deadline-min", type=float)
    s = sub.add_parser("mark-settled")
    s.add_argument("--batch-id", required=True)
    s.add_argument("--note", required=True)
    s.add_argument("--cache", default=".cache/ctxfrontier")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    return {"plan": cmd_plan, "run": cmd_run, "report": cmd_report, "smoke": cmd_smoke,
            "ledger-guard": cmd_ledger_guard, "ledger-show": cmd_ledger_show,
            "resume-batches": cmd_resume_batches, "token-audit": cmd_token_audit,
            "mark-settled": cmd_mark_settled}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
