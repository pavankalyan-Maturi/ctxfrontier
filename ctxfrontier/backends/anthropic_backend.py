"""Real backend: Anthropic Messages API (streaming for latency) and Message
Batches API (half price) for quality-only runs.

The API key is read ONLY from the BENCH_ANTHROPIC_KEY environment variable and
passed explicitly to the client. It is never logged, printed or written.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any

import anthropic

from ..pricing import cost_usd
from ..types import Request, Response, Usage

log = logging.getLogger("ctxfrontier.anthropic")
MAX_PROMPT_TOKENS = 100_000   # Haiku 5.5 price jumps 5x above this


def _client() -> anthropic.Anthropic:
    # Strip whitespace/newlines a pasted secret may carry; they make the
    # x-api-key header illegal (httpx LocalProtocolError) before any request is sent.
    key = (os.environ.get("BENCH_ANTHROPIC_KEY") or "").strip()
    if not key:
        raise RuntimeError("BENCH_ANTHROPIC_KEY is not set")
    return anthropic.Anthropic(api_key=key, max_retries=3, timeout=120.0)


def build_params(req: Request, model: str, profile: dict[str, Any]) -> dict[str, Any]:
    system: Any = req.system
    if req.cache_system:
        system = [{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}]
    params: dict[str, Any] = {"model": model, "max_tokens": req.max_tokens,
                              "system": system, "messages": req.messages}
    if profile.get("thinking"):
        params["thinking"] = profile["thinking"]
    if profile.get("effort"):
        params["output_config"] = {"effort": profile["effort"]}
    return params


def _usage(u: Any) -> Usage:
    return Usage(input_tokens=u.input_tokens or 0, output_tokens=u.output_tokens or 0,
                 cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                 cache_read_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0)


def _text(msg: Any) -> str:
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


class AnthropicBackend:
    name = "anthropic"

    def __init__(self, poll_s: float = 30.0, count_only: bool = False, **_: Any):
        self.client = _client()
        self.poll_s = poll_s
        self.count_only = count_only     # planning: only the free count_tokens endpoint is allowed

    def _paid(self) -> None:
        if getattr(self, "count_only", False):
            raise RuntimeError("count-only backend: generation and batch submission are disabled")

    def complete(self, req: Request, model: str, profile: dict[str, Any]) -> Response:
        self._paid()
        if req.approx_input_tokens() > MAX_PROMPT_TOKENS:
            raise ValueError("prompt over 100K-token cap")
        params = build_params(req, model, profile)
        t0 = time.perf_counter()
        ttft = None
        with self.client.messages.stream(**params) as stream:
            for _ in stream.text_stream:
                if ttft is None:
                    ttft = time.perf_counter() - t0
            msg = stream.get_final_message()
        total = time.perf_counter() - t0
        u = _usage(msg.usage)
        return Response(text=_text(msg), usage=u, model=model, stop_reason=msg.stop_reason or "",
                        ttft_s=ttft if ttft is not None else total, total_s=total,
                        cost_usd=cost_usd(model, u), backend="anthropic")

    def count_tokens(self, req: Request, model: str, profile: dict[str, Any]) -> int:
        """Exact input tokens from the free count_tokens endpoint (no generation)."""
        p = build_params(req, model, profile)
        kw = {"model": model, "system": p["system"], "messages": p["messages"]}
        return int(self.client.messages.count_tokens(**kw).input_tokens)

    def submit(self, reqs: dict[str, Request], model: str, profile: dict[str, Any], *,
               registry=None, phase: str = "") -> str:
        """Create ONE batch for `reqs` and persist its ID before returning."""
        self._paid()
        if len(reqs) > 5000:
            raise ValueError("a batch chunk holds at most 5000 requests")
        b = self.client.messages.batches.create(requests=[
            {"custom_id": k[:64], "params": build_params(r, model, profile)} for k, r in reqs.items()])
        print(f"BATCH_SUBMITTED {b.id} n={len(reqs)} model={model} phase={phase}", flush=True)
        if registry is not None:
            registry.record_submitted(b.id, model, phase, list(reqs))   # raises LedgerWriteError
        return b.id

    # -- Message Batches ---------------------------------------------------------
    def _wait(self, batch_id: str, deadline: float | None) -> None:
        """Poll until the batch has ended. Raises BatchPending past `deadline`
        (a time.monotonic() value), leaving the batch to the resume workflow."""
        from ..batches import BatchPending
        while True:
            b = self.client.messages.batches.retrieve(batch_id)
            if b.processing_status == "ended":
                return
            log.info("batch %s: %s (processing=%s)", batch_id, b.processing_status,
                     b.request_counts.processing)
            if deadline is not None and time.monotonic() + self.poll_s > deadline:
                raise BatchPending(batch_id, b.processing_status)
            time.sleep(self.poll_s)

    def collect(self, batch_id: str, keys: list[str], model: str,
                deadline: float | None = None) -> dict[str, Response]:
        """Wait for an existing batch and return its succeeded results by request
        key. Never submits anything."""
        self._wait(batch_id, deadline)
        by_id = {k[:64]: k for k in keys}
        out: dict[str, Response] = {}
        for res in self.client.messages.batches.results(batch_id):
            k = by_id.get(res.custom_id)
            if k is None:
                continue
            if res.result.type == "succeeded":
                m = res.result.message
                u = _usage(m.usage)
                out[k] = Response(text=_text(m), usage=u, model=model, batch=True,
                                  stop_reason=m.stop_reason or "",
                                  cost_usd=cost_usd(model, u, batch=True), backend="anthropic")
            else:
                log.warning("batch item %s: %s", res.custom_id, res.result.type)
        return out

    def batch(self, reqs: dict[str, Request], model: str, profile: dict[str, Any], *,
              registry=None, phase: str = "", on_chunk=None,
              deadline: float | None = None) -> dict[str, Response]:
        """Send `reqs` through the Message Batches API.

        Requests already covered by a batch in `registry` are collected from that
        batch, never resubmitted. Each new batch ID is persisted to the registry
        and the ledger immediately after creation. `on_chunk(batch_id, keys,
        results)` is called as each batch completes so the caller can cache and
        settle it before the next one."""
        self._paid()
        out: dict[str, Response] = {}
        remaining = list(reqs)
        for k in remaining:
            if reqs[k].approx_input_tokens() > MAX_PROMPT_TOKENS:
                raise ValueError("prompt over 100K-token cap")
        if registry is not None:
            for bid in registry.covering(remaining):
                rec = registry.get(bid)
                print(f"BATCH_REUSED {bid} (already submitted; collecting results, not resubmitting)",
                      flush=True)
                res = self.collect(bid, rec["keys"], rec["model"], deadline)
                if on_chunk:
                    on_chunk(bid, rec["keys"], res)
                out.update({k: v for k, v in res.items() if k in reqs})
                got = set(res)
                remaining = [k for k in remaining if k not in got]   # failed items may be sent anew
        for i in range(0, len(remaining), 5000):
            chunk = remaining[i:i + 5000]
            b = self.client.messages.batches.create(requests=[
                {"custom_id": k[:64], "params": build_params(reqs[k], model, profile)} for k in chunk])
            print(f"BATCH_SUBMITTED {b.id} n={len(chunk)} model={model} phase={phase}", flush=True)
            if registry is not None:
                registry.record_submitted(b.id, model, phase, chunk)   # raises LedgerWriteError
            res = self.collect(b.id, chunk, model, deadline)
            if on_chunk:
                on_chunk(b.id, chunk, res)
            out.update(res)
        return out
