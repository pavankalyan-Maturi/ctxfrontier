"""Cost tracker with a soft auto-stop and a hard cap.

Every response's `usage` block is priced and added. Before each call (or each
batch) the runner asks `can_afford(upper_bound)`; if spent + upper bound would
cross the stop threshold the call is refused and the run stops cleanly.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
from pathlib import Path

log = logging.getLogger("ctxfrontier.budget")


class BudgetExceeded(RuntimeError):
    pass


class LedgerWriteError(RuntimeError):
    """A paid call's cost could not be written to the ledger. Fatal: the run must
    abort, because the cross-run auto-stop can no longer be trusted."""


class CostTracker:
    def __init__(self, stop_at: float = 4.50, hard_cap: float = 5.00, ledger: Path | None = None):
        if stop_at > hard_cap:
            raise ValueError("stop_at must be <= hard_cap")
        self.stop_at = stop_at
        self.hard_cap = hard_cap
        self.spent = 0.0
        self.reserved = 0.0
        self.by_phase: dict[str, float] = {}
        self.ledger = ledger
        self._lock = threading.Lock()
        if ledger and ledger.exists():                       # resume across runs
            for line in ledger.read_text().splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                self.spent += rec["cost"]
                self.by_phase[rec["phase"]] = self.by_phase.get(rec["phase"], 0.0) + rec["cost"]

    def reserve(self, upper_bound: float) -> None:
        """Reserve budget for a call/batch before sending it. Raises if it would
        cross the auto-stop threshold."""
        with self._lock:
            if self.spent + self.reserved + upper_bound > self.stop_at:
                raise BudgetExceeded(
                    f"auto-stop: spent ${self.spent:.4f} + reserved ${self.reserved:.4f} + "
                    f"next ${upper_bound:.4f} would exceed ${self.stop_at:.2f}")
            self.reserved += upper_bound

    def _append(self, rec: dict) -> None:
        """Durably append one record (flush + fsync). Raises LedgerWriteError."""
        if not self.ledger:
            return
        try:
            self.ledger.parent.mkdir(parents=True, exist_ok=True)
            with self.ledger.open("a") as f:
                f.write(json.dumps(rec) + "\n")
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            msg = (f"LEDGER WRITE FAILED ({type(e).__name__}): UNRECORDED SPEND "
                   f"${rec.get('cost', 0.0):.6f} phase={rec.get('phase')} note={rec.get('note', '')}")
            print(msg, file=sys.stderr, flush=True)
            raise LedgerWriteError(msg) from e

    def record(self, phase: str, cost: float = 0.0, note: str = "", **extra) -> None:
        """Write a ledger record (e.g. a batch submission at cost 0, or a seeded
        prior spend) and count its cost."""
        with self._lock:
            self.spent += cost
            if cost:
                self.by_phase[phase] = self.by_phase.get(phase, 0.0) + cost
            self._append({"phase": phase, "cost": cost, "note": note, **extra})

    def check_hard_cap(self) -> None:
        if self.spent > self.hard_cap:
            raise BudgetExceeded(f"HARD CAP breached: ${self.spent:.4f}")

    def remaining(self) -> float:
        with self._lock:
            return self.stop_at - self.spent - self.reserved

    def settle(self, upper_bound: float, actual: float, phase: str, note: str = "",
               check_cap: bool = True) -> None:
        with self._lock:
            self.reserved = max(0.0, self.reserved - upper_bound)
            self.spent += actual                    # counted in memory even if the write below fails
            self.by_phase[phase] = self.by_phase.get(phase, 0.0) + actual
            if actual > 0:
                self._append({"phase": phase, "cost": actual, "note": note})   # raises LedgerWriteError
        log.info("spend +$%.5f -> running total $%.4f (phase %s)", actual, self.spent, phase)
        if check_cap:                               # callers that must persist more state first pass False
            self.check_hard_cap()

    def release(self, upper_bound: float) -> None:
        with self._lock:
            self.reserved = max(0.0, self.reserved - upper_bound)
