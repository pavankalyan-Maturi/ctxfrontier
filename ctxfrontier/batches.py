"""Registry of submitted Message Batches, so a batch is never paid for twice.

GitHub-hosted jobs die at 6 hours while a batch can take up to 24. The batch ID
is therefore written (fsync'd) to `batches-<backend>.jsonl` in the cache dir and
to the spend ledger right after submission, before any polling. Before creating
a batch, the backend asks the registry which already-submitted batches cover the
same requests and collects their results instead (fetching results is free).

Records:
  {"event": "submitted", "batch_id", "model", "phase", "keys": [...], "ts"}
  {"event": "settled",   "batch_id", "cost", "ts"}
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .budget import LedgerWriteError


class BatchPending(RuntimeError):
    """A submitted batch had not ended before the run's deadline. Its ID is
    persisted; collect it later with the resume workflow (no resubmission)."""

    def __init__(self, batch_id: str, status: str = ""):
        super().__init__(f"batch {batch_id} still {status or 'processing'} at the run deadline")
        self.batch_id = batch_id


class BatchRegistry:
    def __init__(self, path: Path, tracker=None):
        self.path = Path(path)
        self.tracker = tracker          # CostTracker: submissions are also written to the spend ledger
        self.submitted: dict[str, dict] = {}
        self.settled: dict[str, float] = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec["event"] == "submitted":
                    self.submitted[rec["batch_id"]] = rec
                elif rec["event"] == "settled":
                    self.settled[rec["batch_id"]] = rec["cost"]

    def _append(self, rec: dict) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(rec) + "\n")
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            raise LedgerWriteError(f"batch registry write failed ({type(e).__name__}) for "
                                   f"{rec.get('batch_id')}") from e

    def record_submitted(self, batch_id: str, model: str, phase: str, keys: list[str]) -> None:
        rec = {"event": "submitted", "batch_id": batch_id, "model": model, "phase": phase,
               "keys": list(keys), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self._append(rec)
        self.submitted[batch_id] = rec
        if self.tracker is not None:
            self.tracker.record("batch_submitted", 0.0, f"{batch_id} n={len(keys)} model={model} phase={phase}",
                                batch_id=batch_id)

    def record_settled(self, batch_id: str, cost: float, note: str | None = None) -> None:
        rec = {"event": "settled", "batch_id": batch_id, "cost": cost,
               "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if note:
            rec["note"] = note
        self._append(rec)
        self.settled[batch_id] = cost

    def get(self, batch_id: str) -> dict | None:
        return self.submitted.get(batch_id)

    def is_settled(self, batch_id: str) -> bool:
        return batch_id in self.settled

    def covering(self, keys) -> list[str]:
        """IDs of already-submitted batches that contain any of these request keys,
        oldest first."""
        ks = set(keys)
        return [bid for bid, rec in self.submitted.items() if ks.intersection(rec["keys"])]
