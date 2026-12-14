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

    def __init__(self, poll_s: float = 30.0, **_: Any):
        self.client = _client()
        self.poll_s = poll_s

    def complete(self, req: Request, model: str, profile: dict[str, Any]) -> Response:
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

    def batch(self, reqs: dict[str, Request], model: str, profile: dict[str, Any]) -> dict[str, Response]:
        out: dict[str, Response] = {}
        keys = list(reqs)
        for i in range(0, len(keys), 5000):
            chunk = keys[i:i + 5000]
            for k in chunk:
                if reqs[k].approx_input_tokens() > MAX_PROMPT_TOKENS:
                    raise ValueError("prompt over 100K-token cap")
            b = self.client.messages.batches.create(requests=[
                {"custom_id": k[:64], "params": build_params(reqs[k], model, profile)} for k in chunk])
            log.info("submitted batch %s with %d requests", b.id, len(chunk))
            while True:
                b = self.client.messages.batches.retrieve(b.id)
                if b.processing_status == "ended":
                    break
                log.info("batch %s: %s (processing=%s)", b.id, b.processing_status,
                         b.request_counts.processing)
                time.sleep(self.poll_s)
            by_id = {k[:64]: k for k in chunk}
            for res in self.client.messages.batches.results(b.id):
                k = by_id[res.custom_id]
                if res.result.type == "succeeded":
                    m = res.result.message
                    u = _usage(m.usage)
                    out[k] = Response(text=_text(m), usage=u, model=model, batch=True,
                                      stop_reason=m.stop_reason or "",
                                      cost_usd=cost_usd(model, u, batch=True), backend="anthropic")
                else:
                    log.warning("batch item %s: %s", res.custom_id, res.result.type)
        return out
