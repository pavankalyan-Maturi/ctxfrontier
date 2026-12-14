"""Core data types shared by workloads, strategies, backends and the runner."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


def approx_tokens(text: str) -> int:
    """Cheap, deterministic token estimate used ONLY for planning and the mock
    backend. Real runs use the `usage` block returned by the API.
    Claude's newer tokenizers produce roughly 1 token per ~3 characters of
    English/structured text; we use 3.0 to err on the high side for budgets."""
    return max(1, int(len(text) / 3.0) + 1)


@dataclass
class Request:
    """One model call. `system`/`messages` are what the API sees.
    `meta` is never sent to the API: it carries the oracle hints the mock
    backend uses and bookkeeping (item id, stage)."""
    system: str
    messages: list[dict[str, Any]]
    max_tokens: int = 512
    cache_system: bool = False          # put a cache_control breakpoint on the system prompt
    meta: dict[str, Any] = field(default_factory=dict)

    def prompt_text(self) -> str:
        parts = [self.system]
        for m in self.messages:
            c = m["content"]
            parts.append(c if isinstance(c, str) else json.dumps(c))
        return "\n".join(parts)

    def approx_input_tokens(self) -> int:
        return approx_tokens(self.prompt_text())

    def cache_key(self, model: str, profile: dict[str, Any], repeat: int, mode: str) -> str:
        blob = json.dumps(
            {"model": model, "profile": profile, "system": self.system, "messages": self.messages,
             "max_tokens": self.max_tokens, "cache_system": self.cache_system,
             "repeat": repeat, "mode": mode},
            sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    @property
    def total_input(self) -> int:
        return self.input_tokens + self.cache_creation_input_tokens + self.cache_read_input_tokens


@dataclass
class Response:
    text: str
    usage: Usage
    model: str
    stop_reason: str = "end_turn"
    ttft_s: float | None = None          # only for synchronous streaming calls
    total_s: float | None = None
    batch: bool = False
    cost_usd: float = 0.0
    cached: bool = False                 # served from the local disk cache
    backend: str = ""

    def to_json(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        d["usage"] = self.usage.__dict__.copy()
        return d

    @staticmethod
    def from_json(d: dict[str, Any]) -> "Response":
        d = dict(d)
        d["usage"] = Usage(**d["usage"])
        return Response(**d)


@dataclass
class Item:
    """One benchmark item: everything a strategy needs to build context, plus gold."""
    item_id: str
    workload: str
    question: str
    gold: Any
    context: dict[str, Any]              # workload-specific raw material (docs, rows, turns...)
    params: dict[str, Any] = field(default_factory=dict)   # e.g. size, turn index
    oracle: dict[str, Any] = field(default_factory=dict)   # hints for the mock backend only


@dataclass
class Outcome:
    """Result of running one strategy on one item (may span several calls)."""
    item_id: str
    workload: str
    strategy: str
    params: dict[str, Any]
    answer: Any
    correct: float
    calls: list[Response]
    repeat: int = 0
    model: str = ""
    error: str | None = None

    @property
    def input_tokens(self) -> int:
        return sum(r.usage.total_input for r in self.calls)

    @property
    def output_tokens(self) -> int:
        return sum(r.usage.output_tokens for r in self.calls)

    @property
    def cost(self) -> float:
        return sum(r.cost_usd for r in self.calls)

    @property
    def latency_s(self) -> float | None:
        if any(r.total_s is None for r in self.calls) or not self.calls:
            return None
        return sum(r.total_s for r in self.calls)   # calls are sequential

    @property
    def ttft_s(self) -> float | None:
        """Time to first token of the FINAL answer = full latency of all earlier
        calls + TTFT of the last call (what a user waiting on the answer sees)."""
        if not self.calls or any(r.total_s is None for r in self.calls):
            return None
        return sum(r.total_s for r in self.calls[:-1]) + (self.calls[-1].ttft_s or 0.0)
