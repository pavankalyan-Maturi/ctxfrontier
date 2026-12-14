"""On-disk response cache so nothing is paid for twice. One JSON file per key."""
from __future__ import annotations

import json
from pathlib import Path

from .types import Response


class DiskCache:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> Response | None:
        p = self._path(key)
        if not p.exists():
            return None
        r = Response.from_json(json.loads(p.read_text()))
        r.cached = True
        return r

    def put(self, key: str, resp: Response) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(resp.to_json()))
        tmp.replace(p)


class TokenCounts:
    """Exact input-token counts from count_tokens, one small file per request key,
    so a prompt is counted once across planning, runs and re-runs."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> int | None:
        p = self._path(key)
        return json.loads(p.read_text())["input_tokens"] if p.exists() else None

    def put(self, key: str, n: int) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"input_tokens": int(n)}))
        tmp.replace(p)
