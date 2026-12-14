from __future__ import annotations

import json

from ..store import AnswerGen, AnswerSpec, ContextStore, Request, Unit, render_units


class RollingSummary(ContextStore):
    """Rolling LLM summary: every k units (arg, default 10) older than the last
    w=6 raw units are folded into a running summary by a model call. The
    summarizer calls are counted in tokens, cost and latency."""
    name = "summary"
    workloads = ("w2_support", "w4_agent", "w5_handoff")
    keep_raw = 6

    def __init__(self, arg: str | None = None):
        super().__init__(arg)
        self.summary = ""

    def _fold(self, spec: AnswerSpec):
        k = int(self.arg or 10)
        old = self.units[:-self.keep_raw] if len(self.units) > self.keep_raw else []
        summ_oracle = spec.oracle.get("summary", {})
        for i in range(0, len(old), k):
            chunk = old[i:i + k]
            req = Request(
                system="You maintain a running memory for an assistant. Keep every concrete fact "
                       "(names, IDs, numbers, dates, addresses, statuses). When a fact changes, keep only the "
                       "newest value. Be concise; no commentary.",
                messages=[{"role": "user", "content":
                           f"Current memory:\n{self.summary or '(empty)'}\n\nNew entries:\n{render_units(chunk)}"
                           "\n\nReturn the updated memory only."}],
                max_tokens=600,
                meta={"oracle": {"emit": self._mock_summary(chunk, spec), "evidence": []},
                      "stage": "summarize", "item_id": spec.item_id})
            resp = yield req
            self.summary = (resp.text or "").strip()
        return self.units[-self.keep_raw:]

    def _mock_summary(self, chunk: list[Unit], spec: AnswerSpec) -> str:
        """Oracle for the MOCK backend only: an idealised summarizer that keeps the
        lines carrying the item's evidence. Never sent to the API."""
        ev = [x for e in spec.oracle.get("final", {}).get("evidence", []) for x in (e if isinstance(e, list) else [e])]
        keep = [ln for u in chunk for ln in u.text.splitlines() if any(e in ln for e in ev)]
        return "\n".join(filter(None, [self.summary] + keep))

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        recent = yield from self._fold(spec)
        ctx = f"Memory of earlier conversation:\n{self.summary or '(none)'}\n\nMost recent entries:\n{render_units(recent)}"
        resp = yield self.final_request(ctx, question, spec)
        return resp.text

    def handoff(self):
        recent = yield from self._fold(AnswerSpec())
        return f"Memory:\n{self.summary}\n\nRecent:\n{render_units(recent)}"


class TypedSlots(ContextStore):
    """Typed context: structured units (tool results, CRM records) carry
    `meta['slots']` = {key: value}. The store keeps one slot per key, newest
    wins (a retention policy), plus the last w=6 raw units. No model calls.
    Applies only where units are structured."""
    name = "typed"
    workloads = ("w4_agent", "w5_handoff")
    keep_raw = 6

    def slot_table(self) -> dict[str, str]:
        slots: dict[str, str] = {}
        for u in self.units:
            for k, v in u.meta.get("slots", {}).items():
                slots[k] = v
        return slots

    def _ctx(self) -> str:
        slots = self.slot_table()
        table = "\n".join(f"{k} = {v}" for k, v in sorted(slots.items()))
        return f"State slots (latest value per key):\n{table}\n\nMost recent entries:\n{render_units(self.units[-self.keep_raw:])}"

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        resp = yield self.final_request(self._ctx(), question, spec)
        return resp.text

    def handoff(self):
        return json.dumps(self.slot_table(), indent=0, sort_keys=True)
        yield  # pragma: no cover
