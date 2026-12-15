"""Plan, estimate, run and log a benchmark configuration.

Quality mode drives every (item, strategy) episode in lock-step: all pending
requests of a round go to the Message Batches API together (50% cheaper), with
small rounds (fewer than `min_batch` requests) sent synchronously instead.
Latency mode runs episodes one at a time with synchronous streaming calls so
TTFT and total time are measured without queueing from our side.

Every response is cached on disk (keyed by the exact request, model, profile,
repeat and mode), so a re-run or resumed run costs nothing for work already
done. Every billed call passes through the CostTracker, which refuses to send a
round whose pessimistic cost would cross the auto-stop threshold.
"""
from __future__ import annotations

import json
import logging
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .backends import make_backend
from .batches import BatchPending, BatchRegistry
from .budget import BudgetExceeded, CostTracker
from .cache import DiskCache, TokenCounts
from .pricing import cost_usd, upper_bound_cost
from .store import extract_answer
from .strategies import supports
from .types import Item, Outcome, Request, Response, Usage
from .workloads import make_workload

log = logging.getLogger("ctxfrontier")
MAX_PROMPT_TOKENS = 100_000   # approx-token guard used only by planning before counts exist
MAX_ACTUAL_TOKENS = 95_000    # refuse any prompt whose count_tokens result is above this
CHUNK_USD = 0.25              # max cost (exact input + max output) of one submission
EST_OUTPUT_FRACTION = 0.5     # planning assumes half of max_tokens is used
INPUT_SAFETY = 1.3            # approx tokenizer -> real tokenizer margin (planning without counts)
LATER_ROUND_SAFETY = 2.5      # chars/3 -> real tokens for prompts not yet countable (set from the token audit)


@dataclass
class Cell:
    workload: str
    sizes: list[int]
    n: int
    strategies: list[str]
    kwargs: dict[str, Any] = field(default_factory=dict)
    repeats: int | None = None       # overrides the run's repeats for this cell


@dataclass
class RunConfig:
    name: str
    model: str
    backend: str = "mock"
    profile: dict[str, Any] = field(default_factory=dict)
    mode: str = "quality"            # quality | latency
    repeats: int = 1
    split: str = "test"
    stop_at: float = 6.900215
    hard_cap: float = 6.900215
    min_batch: int = 20
    concurrency: int = 4
    out_dir: str = "results"
    cache_dir: str = ".cache/ctxfrontier"
    cells: list[Cell] = field(default_factory=list)

    @staticmethod
    def load(path: str | Path, **overrides: Any) -> "RunConfig":
        d = tomllib.loads(Path(path).read_text())
        run = d.get("run", {})
        run.update({k: v for k, v in overrides.items() if v is not None})
        cells = [Cell(**c) for c in d.get("cell", [])]
        return RunConfig(cells=cells, **run)


@dataclass
class Episode:
    item: Item
    strategy: str
    repeat: int
    gen: Any = None
    pending: Request | None = None
    calls: list[Response] = field(default_factory=list)
    done: bool = False
    text: str = ""
    error: str | None = None


# --------------------------------------------------------------------------- planning
def build_episodes(cfg: RunConfig, workloads: set[str] | None = None) -> list[Episode]:
    eps = []
    for cell in cfg.cells:
        if workloads and cell.workload not in workloads:
            continue
        wl = make_workload(cell.workload)
        for size in cell.sizes:
            for item in wl.items(cfg.split, size, cell.n, **cell.kwargs):
                for s in cell.strategies:
                    if not supports(s, cell.workload):
                        continue
                    if item.params.get("output_mode") == "prose" and not s.startswith("full"):
                        continue          # the output-representation test runs on one context strategy
                    for r in range(cell.repeats or cfg.repeats):
                        eps.append(Episode(item, s, r))
    return eps


def resume_from_cache(cfg: RunConfig, ep: Episode, disk: DiskCache):
    """Replay an episode through cached responses (free). Returns (generator, first
    uncached request), or (None, None) if the episode already finished."""
    gen = make_workload(ep.item.workload).episode(ep.item, ep.strategy)
    try:
        req = next(gen)
        while True:
            req.meta["repeat"] = ep.repeat
            hit = disk.get(req.cache_key(cfg.model, cfg.profile, ep.repeat, cfg.mode))
            if hit is None:
                return gen, req
            req = gen.send(hit)
    except StopIteration:
        return None, None


def estimate(cfg: RunConfig, episodes: list[Episode], counter=None, disk: DiskCache | None = None) -> dict[str, Any]:
    """Dry-run every episode on the mock backend to count calls and tokens, then
    price them with the target model.

    With `counter(episode, request) -> int` (exact count_tokens, free), the FIRST
    request of each episode is priced from its exact token count and refused if
    over MAX_ACTUAL_TOKENS. Later requests depend on the model's answers, so they
    are estimated with chars/3 x LATER_ROUND_SAFETY; treat that part as an estimate."""
    from .backends.mock import MockBackend
    mock = MockBackend(noise=0.0)
    batch = cfg.mode == "quality"
    per = []
    for ep in episodes:
        calls, ub, est, too_long, exact = 0, 0.0, 0.0, False, 0.0
        if disk is not None:        # continue from what is already answered (cache), at no cost
            gen, req = resume_from_cache(cfg, ep, disk)
            if gen is None:
                per.append({"calls": 0, "upper": 0.0, "est": 0.0, "too_long": False, "first_exact": 0.0,
                            "finished": True})
                continue
        else:
            gen = make_workload(ep.item.workload).episode(ep.item, ep.strategy)
            req = None
        try:
            if req is None:
                req = next(gen)
            while True:
                n_in = req.approx_input_tokens()
                if calls == 0 and counter is not None:
                    n = counter(ep, req)          # None: already answered and cached -> costs nothing
                    if n is not None:
                        too_long |= n > MAX_ACTUAL_TOKENS
                        exact = exact_cost(cfg.model, req, n, batch)
                        ub += exact
                        est += upper_bound_cost(cfg.model, n, int(req.max_tokens * EST_OUTPUT_FRACTION), batch,
                                                req.cache_system)
                else:
                    too_long |= n_in > MAX_PROMPT_TOKENS
                    n_up = int(n_in * (LATER_ROUND_SAFETY if counter is not None else INPUT_SAFETY))
                    ub += upper_bound_cost(cfg.model, n_up, req.max_tokens, batch, req.cache_system)
                    est += upper_bound_cost(cfg.model, n_up, int(req.max_tokens * EST_OUTPUT_FRACTION), batch,
                                            req.cache_system)
                calls += 1
                req = gen.send(mock.complete(req, "mock-model", {}))
        except StopIteration:
            pass
        per.append({"calls": calls, "upper": ub, "est": est, "too_long": too_long, "first_exact": exact,
                    "finished": False})
    return {"episodes": len(episodes), "already_finished": sum(p["finished"] for p in per),
            "calls": sum(p["calls"] for p in per),
            "est_usd": sum(p["est"] for p in per), "upper_usd": sum(p["upper"] for p in per),
            "next_request_exact_upper_usd": sum(p["first_exact"] for p in per),
            "cells": _cells(episodes, per),
            "too_long": sum(p["too_long"] for p in per), "per": per}


def _cells(episodes: list[Episode], per: list[dict]) -> list[dict]:
    acc: dict[tuple, dict] = {}
    for e, p in zip(episodes, per):
        k = (e.item.workload, e.strategy, e.item.params.get("size"), e.item.params.get("output_mode", ""))
        c = acc.setdefault(k, {"cell": "@".join(map(str, (k[1], k[2]) + ((k[3],) if k[3] else ()))),
                               "workload": k[0], "episodes": 0, "finished": 0, "over_cap": 0,
                               "calls": 0, "upper_usd": 0.0, "est_usd": 0.0})
        c["episodes"] += 1
        c["finished"] += p["finished"]
        c["over_cap"] += p["too_long"]
        c["calls"] += p["calls"]
        c["upper_usd"] = round(c["upper_usd"] + p["upper"], 6)
        c["est_usd"] = round(c["est_usd"] + p["est"], 6)
    return [acc[k] for k in sorted(acc, key=lambda k: tuple(map(str, k)))]


def trim_to_budget(cfg: RunConfig, episodes: list[Episode], budget: float,
                   counter=None, disk: DiskCache | None = None) -> tuple[list[Episode], dict]:
    """Drop the highest-index items of each (workload, size) cell, round-robin,
    until the PESSIMISTIC estimate fits the budget. Also drops over-long prompts."""
    plan = estimate(cfg, episodes, counter, disk)
    keep = [(e, p) for e, p in zip(episodes, plan["per"]) if not p["too_long"]]
    def upper(xs): return sum(p["upper"] for _, p in xs)
    while keep and upper(keep) > budget:
        # remove all episodes of the item with the largest index in the most expensive cell
        cost_by_cell: dict[tuple, float] = {}
        for e, p in keep:
            k = (e.item.workload, e.item.params.get("size"))
            cost_by_cell[k] = cost_by_cell.get(k, 0) + p["upper"]
        cell = max(cost_by_cell, key=cost_by_cell.get)
        ids = sorted({e.item.item_id for e, _ in keep if (e.item.workload, e.item.params.get("size")) == cell})
        victim = ids[-1]
        keep = [(e, p) for e, p in keep if e.item.item_id != victim]
    trimmed = [e for e, _ in keep]
    info = estimate(cfg, trimmed, counter, disk)
    info["dropped_episodes"] = len(episodes) - len(trimmed)
    info.pop("per")
    return trimmed, info


# --------------------------------------------------------------------------- running
class Runner:
    def __init__(self, cfg: RunConfig, out: Path | None = None, batch_deadline_min: float | None = None):
        self.cfg = cfg
        self.out = Path(out or Path(cfg.out_dir) / cfg.name)
        self.out.mkdir(parents=True, exist_ok=True)
        cache_root = Path(cfg.cache_dir)
        self.cache = DiskCache(cache_root / "responses")
        self.tracker = CostTracker(cfg.stop_at, cfg.hard_cap, ledger=cache_root / f"ledger-{cfg.backend}.jsonl")
        self.counts = TokenCounts(cache_root / "token_counts" / cfg.model)
        self.refused: dict[str, int] = {}
        self.registry = BatchRegistry(cache_root / f"batches-{cfg.backend}.jsonl", tracker=self.tracker)
        self.deadline = time.monotonic() + batch_deadline_min * 60 if batch_deadline_min else None
        self.backend = make_backend(cfg.backend)
        self.calls_log = (self.out / "calls.jsonl").open("w")
        self.stopped: str | None = None

    # -- one request, cache-aware ------------------------------------------------
    def _key(self, ep: Episode, req: Request) -> str:
        return req.cache_key(self.cfg.model, self.cfg.profile, ep.repeat, self.cfg.mode)

    def _log_call(self, ep: Episode, req: Request, resp: Response) -> None:
        rec = {"item_id": ep.item.item_id, "strategy": ep.strategy, "repeat": ep.repeat,
               "stage": req.meta.get("stage"), "model": resp.model, "batch": resp.batch, "cached": resp.cached,
               "usage": resp.usage.__dict__, "cost_usd": resp.cost_usd, "ttft_s": resp.ttft_s,
               "total_s": resp.total_s, "stop_reason": resp.stop_reason, "backend": resp.backend}
        self.calls_log.write(json.dumps(rec) + "\n")
        self.calls_log.flush()

    def _ub(self, req: Request, batch: bool) -> float:
        return upper_bound_cost(self.cfg.model, int(req.approx_input_tokens() * INPUT_SAFETY), req.max_tokens,
                                batch, req.cache_system)

    def _count(self, key: str, req: Request) -> int:
        """Exact input tokens (count_tokens; free), cached per request key."""
        n = self.counts.get(key)
        if n is None:
            n = self.backend.count_tokens(req, self.cfg.model, self.cfg.profile)
            self.counts.put(key, n)
        return n

    def _exact_cost(self, req: Request, n_in: int, batch: bool) -> float:
        """Cost bound with EXACT input tokens: only output is bounded (by max_tokens).
        A cached system prompt is priced as a cache write, its most expensive case."""
        return exact_cost(self.cfg.model, req, n_in, batch)

    def _send(self, eps_reqs: list[tuple[Episode, Request]], use_batch: bool) -> dict[str, Response]:
        """Send unique uncached requests; returns key -> Response (cached ones included).

        Every uncached request is counted with count_tokens first. Prompts over
        MAX_ACTUAL_TOKENS are refused. The rest are split into chunks of at most
        CHUNK_USD (exact input cost + max output cost); a chunk is refused, and the
        run stops, if it costs more than the budget that is left."""
        out: dict[str, Response] = {}
        todo: dict[str, Request] = {}
        for ep, req in eps_reqs:
            req.meta["repeat"] = ep.repeat
            k = self._key(ep, req)
            hit = self.cache.get(k)
            if hit is not None:
                out[k] = hit
            else:
                todo[k] = req
        if not todo or self.cfg.backend == "replay":   # replay: cached responses only, never send
            return out
        cost: dict[str, float] = {}
        for k, r in list(todo.items()):
            n = self._count(k, r)
            if n > MAX_ACTUAL_TOKENS:
                self.refused[k] = n
                del todo[k]
                log.warning("refused: prompt has %d input tokens (> %d)", n, MAX_ACTUAL_TOKENS)
            else:
                cost[k] = self._exact_cost(r, n, use_batch)
        phase = f"{self.cfg.name}:{self.cfg.mode}"
        chunks: list[list[str]] = []
        cur, cur_cost = [], 0.0
        for k in todo:
            if cur and (cur_cost + cost[k] > CHUNK_USD or len(cur) >= 5000):
                chunks.append(cur)
                cur, cur_cost = [], 0.0
            cur.append(k)
            cur_cost += cost[k]
        if cur:
            chunks.append(cur)

        def settle(batch_id: str, keys: list[str], res: dict[str, Response], reserved: float) -> None:
            # Cache first so a paid result is never paid for twice; then ledger, then
            # registry; only then may the hard-cap check fire.
            for k, r in res.items():
                self.cache.put(k, r)
                out[k] = r
            actual = sum(r.cost_usd for r in res.values())
            if batch_id and self.registry.is_settled(batch_id):
                self.tracker.release(reserved)
                return
            self.tracker.settle(reserved, actual, phase=phase, check_cap=False,
                                note=f"{batch_id or 'sync'}: {len(res)}/{len(keys)} ok")
            if batch_id:
                self.registry.record_settled(batch_id, actual)
            self.tracker.check_hard_cap()

        try:
            if use_batch:
                submitted: list[tuple[str, list[str], float]] = []
                for chunk in chunks:
                    reuse = self.registry.covering(chunk)
                    covered: set[str] = set()
                    for bid in reuse:                   # never re-submit: collect the existing batch(es)
                        rec = self.registry.get(bid)
                        covered.update(rec["keys"])
                        if any(b == bid for b, _, _ in submitted):
                            continue
                        print(f"BATCH_REUSED {bid} (collecting, not re-submitting)", flush=True)
                        submitted.append((bid, rec["keys"], 0.0))
                    chunk = [k for k in chunk if k not in covered]
                    if not chunk:
                        continue
                    cc = sum(cost[k] for k in chunk)
                    try:
                        self.tracker.reserve(cc)    # refuses if the chunk costs more than what is left
                    except BudgetExceeded as e:     # stop submitting, but still collect what was sent
                        self.stopped = str(e)
                        log.warning("%s", e)
                        break
                    try:
                        bid = self.backend.submit({k: todo[k] for k in chunk}, self.cfg.model, self.cfg.profile,
                                                  registry=self.registry, phase=phase)
                    except Exception:
                        self.tracker.release(cc)
                        raise
                    submitted.append((bid, chunk, cc))
                for bid, keys, cc in submitted:
                    try:
                        res = self.backend.collect(bid, keys, self.cfg.model, self.deadline)
                    except Exception:
                        self.tracker.release(cc)
                        raise
                    settle(bid, keys, res, cc)
            else:
                for chunk in chunks:
                    cc = sum(cost[k] for k in chunk)
                    self.tracker.reserve(cc)
                    with ThreadPoolExecutor(max(1, self.cfg.concurrency)) as pool:
                        futs = {k: pool.submit(self._complete_safe, todo[k]) for k in chunk}
                        res = {k: r for k, r in ((k, f.result()) for k, f in futs.items()) if r is not None}
                    settle("", chunk, res, cc)
        except BudgetExceeded as e:                 # stop cleanly; keep what was already answered
            self.stopped = str(e)
            log.warning("%s", e)
        return out

    def _complete_safe(self, req: Request) -> Response | None:
        try:
            return self.backend.complete(req, self.cfg.model, self.cfg.profile)
        except Exception as e:  # noqa: BLE001  (logged, episode marked failed)
            log.warning("call failed: %s", type(e).__name__)
            return None

    # -- episode stepping ----------------------------------------------------------
    def _start(self, ep: Episode) -> None:
        ep.gen = make_workload(ep.item.workload).episode(ep.item, ep.strategy)
        self._advance(ep, None)

    def _advance(self, ep: Episode, resp: Response | None) -> None:
        try:
            ep.pending = next(ep.gen) if resp is None else ep.gen.send(resp)
            if ep.pending.approx_input_tokens() > MAX_PROMPT_TOKENS:
                ep.error, ep.done, ep.pending = "prompt_over_100k", True, None
        except StopIteration as s:
            ep.text, ep.done, ep.pending = s.value or "", True, None

    def _feed(self, ep: Episode, req: Request, resp: Response | None) -> None:
        if resp is None:
            k = self._key(ep, req)
            ep.error = ("not_run" if self.cfg.backend == "replay" else "prompt_over_95k" if k in self.refused
                        else "budget_stop" if self.stopped else "call_failed")
            ep.done, ep.pending = True, None
            return
        self._log_call(ep, req, resp)
        ep.calls.append(resp)
        if resp.stop_reason == "refusal":
            ep.error, ep.done, ep.pending = "refusal", True, None
            return
        self._advance(ep, resp)

    def run_quality(self, episodes: list[Episode]) -> None:
        for ep in episodes:
            self._start(ep)
        rnd = 0
        while True:
            active = [e for e in episodes if not e.done and e.pending is not None]
            if not active:
                break
            pairs = [(e, e.pending) for e in active]
            use_batch = self.cfg.backend != "mock" and len(pairs) >= self.cfg.min_batch
            if self.cfg.backend == "mock":
                use_batch = len(pairs) >= self.cfg.min_batch    # exercise both paths in tests
            log.info("round %d: %d requests (%s)", rnd, len(pairs), "batch" if use_batch else "sync")
            try:
                res = self._send(pairs, use_batch)
            except BudgetExceeded as e:
                self.stopped = str(e)
                log.warning("%s", e)
                for ep in active:
                    ep.error, ep.done = "budget_stop", True
                break
            except BatchPending as e:
                self.stopped = f"batch_pending: {e.batch_id}"
                log.warning("%s; collect it with the resume_batches workflow", e)
                for ep in active:
                    ep.error, ep.done = "batch_pending", True
                break
            for ep, req in pairs:
                self._feed(ep, req, res.get(self._key(ep, req)))
            if self.stopped:
                for ep in episodes:
                    if not ep.done:
                        ep.error, ep.done, ep.pending = "budget_stop", True, None
                break
            rnd += 1

    def run_latency(self, episodes: list[Episode]) -> None:
        for ep in episodes:
            if self.stopped:
                ep.error, ep.done = "budget_stop", True
                continue
            self._start(ep)
            while not ep.done and ep.pending is not None:
                req = ep.pending
                try:
                    res = self._send([(ep, req)], use_batch=False)
                except BudgetExceeded as e:
                    self.stopped = str(e)
                    ep.error, ep.done = "budget_stop", True
                    break
                self._feed(ep, req, res.get(self._key(ep, req)))
                if self.stopped and not ep.done:
                    ep.error, ep.done = "budget_stop", True

    def run(self, episodes: list[Episode]) -> list[Outcome]:
        t0 = time.time()
        (self.run_quality if self.cfg.mode == "quality" else self.run_latency)(episodes)
        outcomes = []
        with (self.out / "outcomes.jsonl").open("w") as f:
            for ep in episodes:
                wl = make_workload(ep.item.workload)
                ans = extract_answer(ep.text) if not ep.error else ""
                o = Outcome(ep.item.item_id, ep.item.workload, ep.strategy, ep.item.params, ans,
                            wl.score(ans, ep.item.gold) if not ep.error else 0.0, ep.calls, ep.repeat,
                            self.cfg.model, ep.error)
                outcomes.append(o)
                f.write(json.dumps(outcome_record(o, ep.item.gold)) + "\n")
        meta = {"name": self.cfg.name, "model": self.cfg.model, "backend": self.cfg.backend,
                "mode": self.cfg.mode, "profile": self.cfg.profile, "split": self.cfg.split,
                "episodes": len(episodes), "spent_total_usd": round(self.tracker.spent, 6),
                "stop_at": self.cfg.stop_at, "stopped": self.stopped, "wall_s": round(time.time() - t0, 2),
                "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        (self.out / "run_meta.json").write_text(json.dumps(meta, indent=2))
        self.calls_log.close()
        return outcomes


def exact_cost(model: str, req: Request, n_in: int, batch: bool) -> float:
    """Exact input tokens priced at their most expensive case (a cache write when the
    system prompt is cached) plus every max_tokens output token."""
    if req.cache_system:
        u = Usage(cache_creation_input_tokens=n_in, output_tokens=req.max_tokens)
    else:
        u = Usage(input_tokens=n_in, output_tokens=req.max_tokens)
    return cost_usd(model, u, batch)


def outcome_record(o: Outcome, gold: Any) -> dict[str, Any]:
    return {"item_id": o.item_id, "workload": o.workload, "strategy": o.strategy, "params": o.params,
            "repeat": o.repeat, "model": o.model, "answer": o.answer, "gold": gold, "correct": o.correct,
            "error": o.error, "n_calls": len(o.calls), "input_tokens": o.input_tokens,
            "output_tokens": o.output_tokens, "cost_usd": o.cost,
            "cache_read_tokens": sum(r.usage.cache_read_input_tokens for r in o.calls),
            "latency_s": o.latency_s, "ttft_s": o.ttft_s,
            "backend": o.calls[0].backend if o.calls else ""}


def load_outcomes(run_dir: str | Path) -> list[dict[str, Any]]:
    p = Path(run_dir) / "outcomes.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


__all__ = ["RunConfig", "Runner", "build_episodes", "estimate", "trim_to_budget", "load_outcomes", "cost_usd"]
