from __future__ import annotations

from ..formats import render_table
from ..store import AnswerGen, AnswerSpec, ContextStore, Unit, render_units


def render(units: list[Unit], fmt: str | None) -> str:
    """Rows are rendered as one table in `fmt`; other units as tagged text."""
    rows = [u for u in units if u.kind == "row"]
    rest = [u for u in units if u.kind != "row"]
    parts = []
    if rows:
        parts.append(render_table([u.meta for u in rows], fmt or "csv"))
    if rest:
        parts.append(render_units(rest))
    return "\n\n".join(parts)


class Full(ContextStore):
    """Baseline: everything in context. Arg = table format (csv|json|md|kv)."""
    name = "full"

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        resp = yield self.final_request(render(self.units, self.arg), question, spec)
        return resp.text


class Window(ContextStore):
    """Sliding window: keep the most recent units that fit in a token budget (arg, default 4000)."""
    name = "window"

    def evict(self, budget_tokens: int) -> None:
        kept, used = [], 0
        for u in reversed(self.units):
            if used + u.tokens > budget_tokens:
                break
            kept.append(u)
            used += u.tokens
        self.units = list(reversed(kept))

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        self.evict(int(self.arg or 4000))
        resp = yield self.final_request(render(self.units, "csv"), question, spec)
        return resp.text


class CacheLayout(ContextStore):
    """Full context, laid out for prefix caching: the stable context goes in a
    cached system block, the volatile question last. Arg = table format."""
    name = "cache"

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        resp = yield self.final_request(render(self.units, self.arg), question, spec, cache_context=True)
        return resp.text
