"""Deterministic mock backend.

It exists to test the HARNESS (plumbing, usage accounting, caching, budget
auto-stop, batching, metrics, plots). It does NOT model how a real LLM behaves,
and nothing it produces is evidence for or against any hypothesis.

Answer rule: each request may carry `meta["oracle"]` with the gold output and
the evidence strings it needs. If every evidence string is present in the
prompt, the mock emits the gold output; otherwise it emits "UNKNOWN". A seeded
5% flip adds noise so that metrics/CI code sees variance. There is
deliberately NO length penalty, so mock results cannot "confirm" context rot.
Latency: TTFT = 0.30 s + 20 us/input token, decode = 150 tok/s, +/-10% seeded jitter.
"""
from __future__ import annotations

import hashlib
import random
from typing import Any

from ..pricing import cost_usd
from ..types import Request, Response, Usage, approx_tokens


class MockBackend:
    name = "mock"

    def __init__(self, noise: float = 0.05, **_: Any):
        self.noise = noise
        self.calls = 0
        self._warm: set[str] = set()     # simulated prompt-cache prefixes

    def _answer(self, req: Request, rng: random.Random) -> str:
        o = req.meta.get("oracle", {})
        gold = o.get("emit", "UNKNOWN")
        prompt = req.prompt_text()
        ok = all((any(x in prompt for x in e) if isinstance(e, list) else e in prompt)
                 for e in o.get("evidence", []))   # a list entry = any-of alternatives
        if not ok:
            return o.get("fallback", "UNKNOWN")
        if rng.random() < self.noise:
            return o.get("wrong", "UNKNOWN")
        return str(gold)

    def _usage(self, req: Request, text: str) -> Usage:
        n_in = req.approx_input_tokens()
        u = Usage(output_tokens=approx_tokens(text))
        if req.cache_system:
            n_sys = approx_tokens(req.system)
            h = hashlib.sha256(req.system.encode()).hexdigest()
            if h in self._warm:
                u.cache_read_input_tokens = n_sys
            else:
                u.cache_creation_input_tokens = n_sys
                self._warm.add(h)
            u.input_tokens = max(0, n_in - n_sys)
        else:
            u.input_tokens = n_in
        return u

    def _seed(self, req: Request, model: str) -> random.Random:
        h = hashlib.sha256((model + req.prompt_text() + str(req.meta.get("repeat", 0))).encode()).hexdigest()
        return random.Random(int(h[:12], 16))

    def complete(self, req: Request, model: str, profile: dict[str, Any]) -> Response:
        self.calls += 1
        rng = self._seed(req, model)
        text = self._answer(req, rng)
        u = self._usage(req, text)
        jit = lambda: 1.0 + rng.uniform(-0.1, 0.1)  # noqa: E731
        prefill_tokens = u.input_tokens + u.cache_creation_input_tokens + 0.1 * u.cache_read_input_tokens
        ttft = (0.30 + 20e-6 * prefill_tokens) * jit()
        total = ttft + (u.output_tokens / 150.0) * jit()
        return Response(text=text, usage=u, model=model, ttft_s=ttft, total_s=total,
                        cost_usd=cost_usd("mock-model", u), backend="mock")

    def batch(self, reqs: dict[str, Request], model: str, profile: dict[str, Any], *,
              on_chunk=None, **_: Any) -> dict[str, Response]:
        out = {}
        for k, r in reqs.items():
            self.calls += 1
            rng = self._seed(r, model)
            text = self._answer(r, rng)
            u = self._usage(r, text)
            out[k] = Response(text=text, usage=u, model=model, batch=True,
                              cost_usd=cost_usd("mock-model", u, batch=True), backend="mock")
        if on_chunk:
            on_chunk(f"mockbatch_{self.calls}", list(reqs), out)
        return out
