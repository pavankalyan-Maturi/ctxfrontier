"""Offline backend: serves ONLY responses already in the disk cache.

Used to re-score a run from cached responses at zero cost. It holds no client
and cannot make any API call; the runner never sends uncached requests to it
(they are recorded as `not_run`)."""
from __future__ import annotations

from typing import Any

from ..types import Request, Response


class ReplayBackend:
    name = "replay"

    def __init__(self, **_: Any):
        pass

    def complete(self, req: Request, model: str, profile: dict[str, Any]) -> Response:
        raise RuntimeError("replay backend never calls a model")

    def count_tokens(self, req: Request, model: str, profile: dict[str, Any]) -> int:
        raise RuntimeError("replay backend never calls a model")

    def batch(self, reqs, model, profile, **_: Any) -> dict[str, Response]:
        raise RuntimeError("replay backend never calls a model")
