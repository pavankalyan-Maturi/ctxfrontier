from __future__ import annotations

from typing import Any, Protocol

from ..types import Request, Response


class Backend(Protocol):
    name: str

    def complete(self, req: Request, model: str, profile: dict[str, Any]) -> Response:
        """Synchronous streaming call; must fill ttft_s and total_s."""

    def batch(self, reqs: dict[str, Request], model: str, profile: dict[str, Any], *,
              registry: Any = None, phase: str = "", on_chunk: Any = None,
              deadline: float | None = None) -> dict[str, Response]:
        """Quality-only calls through a batch interface (no latency fields).
        Calls on_chunk(batch_id, keys, results) as each batch completes."""
