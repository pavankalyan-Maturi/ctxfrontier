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
from .cache import DiskCache
from .pricing import cost_usd, upper_bound_cost
from .store import extract_answer
from .strategies import supports
from .types import Item, Outcome, Request, Response
from .workloads import make_workload

log = logging.getLogger("ctxfrontier")
MAX_PROMPT_TOKENS = 100_000
EST_OUTPUT_FRACTION = 0.5     # planning assumes half of max_tokens is used
INPUT_SAFETY = 1.3            # approx tokenizer -> real tokenizer margin for reservations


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
    stop_at: float = 4.50
    hard_cap: float = 5.00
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


def estimate(cfg: RunConfig, episodes: list[Episode]) -> dict[str, Any]:
    """Dry-run every episode on the mock backend to count calls and tokens, then
    price them with the target model. Multi-round strategies are estimated with
    the idealised mock's behaviour, so treat the figure as an estimate."""
    from .backends.mock import MockBackend
    mock = MockBackend(noise=0.0)
    batch = cfg.mode == "quality"
    per = []
    for ep in episodes:
        gen = make_workload(ep.item.workload).episode(ep.item, ep.strategy)
        calls, ub, est, too_long = 0, 0.0, 0.0, False
        try:
            req = next(gen)
            while True:
                n_in = req.approx_input_tokens()
                too_long |= n_in > MAX_PROMPT_TOKENS
                calls += 1
                ub += upper_bound_cost(cfg.model, int(n_in * INPUT_SAFETY), req.max_tokens, batch, req.cache_system)
                est += upper_bound_cost(cfg.model, n_in, int(req.max_tokens * EST_OUTPUT_FRACTION), batch,
                                        req.cache_system)
                req = gen.send(mock.complete(req, "mock-model", {}))
        except StopIteration:
            pass
        per.append({"calls": calls, "upper": ub, "est": est, "too_long": too_long})
    return {"episodes": len(episodes), "calls": sum(p["calls"] for p in per),
            "est_usd": sum(p["est"] for p in per), "upper_usd": sum(p["upper"] for p in per),
            "too_long": sum(p["too_long"] for p in per), "per": per}


def trim_to_budget(cfg: RunConfig, episodes: list[Episode], budget: float) -> tuple[list[Episode], dict]:
    """Drop the highest-index items of each (workload, size) cell, round-robin,
    until the PESSIMISTIC estimate fits the budget. Also drops over-long prompts."""
    plan = estimate(cfg, episodes)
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
    info = estimate(cfg, trimmed)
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

    def _send(self, eps_reqs: list[tuple[Episode, Request]], use_batch: bool) -> dict[str, Response]:
        """Send unique uncached requests; returns key -> Response (cached ones included)."""
        out: dict[str, Response] = {}
        todo: dict[str, Request] = {}
        for ep, req in eps_reqs:
            if req.approx_input_tokens() > MAX_PROMPT_TOKENS:
                continue
            req.meta["repeat"] = ep.repeat
            k = self._key(ep, req)
            hit = self.cache.get(k)
            if hit is not None:
                out[k] = hit
            else:
                todo[k] = req
        if not todo or self.cfg.backend == "replay":   # replay: cached responses only, never send
            return out
        ub_by_key = {k: self._ub(r, use_batch) for k, r in todo.items()}
        ub = sum(ub_by_key.values())
        phase = f"{self.cfg.name}:{self.cfg.mode}"
        self.tracker.reserve(ub)               # raises BudgetExceeded -> caller stops cleanly
        settled_ub = 0.0

        def on_chunk(batch_id: str, keys: list[str], res: dict[str, Response]) -> None:
            # Cache first so a paid result is never paid for again, then write the cost.
            nonlocal settled_ub
            for k, r in res.items():
                self.cache.put(k, r)
            cub = sum(ub_by_key.get(k, 0.0) for k in keys)
            settled_ub += cub
            if self.registry.is_settled(batch_id):     # already counted (e.g. by the resume workflow)
                self.tracker.release(cub)
                return
            actual = sum(r.cost_usd for r in res.values())
            self.tracker.settle(cub, actual, phase=phase,      # raises LedgerWriteError -> run aborts
                                note=f"batch {batch_id}: {len(res)}/{len(keys)} ok")
            if self.cfg.backend != "mock":
                self.registry.record_settled(batch_id, actual)

        try:
            if use_batch:
                res = self.backend.batch(todo, self.cfg.model, self.cfg.profile, registry=self.registry
                                         if self.cfg.backend != "mock" else None, phase=phase,
                                         on_chunk=on_chunk, deadline=self.deadline)
            else:
                with ThreadPoolExecutor(max(1, self.cfg.concurrency)) as pool:
                    futs = {k: pool.submit(self._complete_safe, r) for k, r in todo.items()}
                    res = {k: r for k, r in ((k, f.result()) for k, f in futs.items()) if r is not None}
                for k, r in res.items():
                    self.cache.put(k, r)
                actual = sum(r.cost_usd for r in res.values())
                settled_ub = ub
                self.tracker.settle(ub, actual, phase=phase,   # raises LedgerWriteError -> run aborts
                                    note=f"{len(res)}/{len(todo)} ok, batch=False")
        finally:
            self.tracker.release(max(0.0, ub - settled_ub))
        out.update(res)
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
            ep.error = "not_run" if self.cfg.backend == "replay" else "call_failed"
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
