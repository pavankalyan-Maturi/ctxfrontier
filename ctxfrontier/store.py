"""The ContextStore interface: context as a data structure.

A strategy is an implementation of this abstract interface. Workloads feed it
units (documents, conversation turns, tool outputs, table rows) through
`insert`/`update`; the runner then asks it to `answer` a question, which is a
generator that may yield several model calls (e.g. fetch rounds) and finally
returns the answer text. `handoff` serializes the store for the next agent in a
multi-agent chain; `compress`/`evict` are hooks strategies use internally.

    gen = store.answer(question, spec)
    req = next(gen)            # Request
    req = gen.send(response)   # ... until StopIteration(value=final_text)
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Generator

from .types import Request, Response, approx_tokens

ANSWER_INSTR = ("Answer using only the context. If the answer is not in the context, say UNKNOWN. "
                "End your reply with a final line of the form `ANSWER: <answer>` and keep the reply short.")


@dataclass
class Unit:
    uid: str
    text: str
    kind: str = "text"            # doc | turn | tool | row | handoff
    title: str = ""
    meta: dict[str, Any] = field(default_factory=dict)   # e.g. row dict, structured slots

    @property
    def tokens(self) -> int:
        return approx_tokens(self.text)


@dataclass
class AnswerSpec:
    """How the final answer must look, plus mock-oracle hints for each stage."""
    instructions: str = ANSWER_INSTR
    max_tokens: int = 400
    equal_cap: int | None = None     # when set, EVERY model call of the strategy uses this max_tokens
    oracle: dict[str, Any] = field(default_factory=dict)
    item_id: str = ""


AnswerGen = Generator[Request, Response, str]


class ContextStore(ABC):
    name = "abstract"
    #: workloads this strategy applies to (None = all)
    workloads: tuple[str, ...] | None = None

    def __init__(self, arg: str | None = None):
        self.arg = arg
        self.units: list[Unit] = []
        self._index: dict[str, int] = {}

    @property
    def label(self) -> str:
        return f"{self.name}:{self.arg}" if self.arg else self.name

    # ---- mutation -------------------------------------------------------
    def insert(self, unit: Unit) -> None:
        self._index[unit.uid] = len(self.units)
        self.units.append(unit)

    def update(self, uid: str, text: str, meta: dict[str, Any] | None = None) -> None:
        u = self.units[self._index[uid]]
        u.text = text
        if meta is not None:
            u.meta = meta

    def evict(self, budget_tokens: int) -> None:
        """Default: no eviction. Strategies override."""

    def compress(self) -> Generator[Request, Response, None]:
        """Optional model-assisted compression; default does nothing."""
        return
        yield  # pragma: no cover

    # ---- read paths -----------------------------------------------------
    @abstractmethod
    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        ...

    def handoff(self) -> Generator[Request, Response, str]:
        """Serialize the store for the next agent. Default: full raw context."""
        return render_units(self.units)
        yield  # pragma: no cover

    # ---- helpers --------------------------------------------------------
    def final_request(self, context: str, question: str, spec: AnswerSpec, *,
                      cache_context: bool = False, stage: str = "final") -> Request:
        o = dict(spec.oracle.get(stage, spec.oracle.get("final", {})))
        meta = {"oracle": o, "stage": stage, "item_id": spec.item_id}
        if cache_context:
            return Request(system=f"You are a precise assistant.\n\n<context>\n{context}\n</context>",
                           messages=[{"role": "user", "content": f"{question}\n\n{spec.instructions}"}],
                           max_tokens=spec.max_tokens, cache_system=True, meta=meta)
        return Request(system="You are a precise assistant.",
                       messages=[{"role": "user", "content":
                                  f"<context>\n{context}\n</context>\n\n{question}\n\n{spec.instructions}"}],
                       max_tokens=spec.max_tokens, meta=meta)


def render_units(units: list[Unit]) -> str:
    return "\n\n".join(f"[{u.uid}] {u.title + ': ' if u.title else ''}{u.text}" for u in units)


ANS_RE = re.compile(r"ANSWER:\s*(.+)", re.IGNORECASE)


def extract_answer(text: str) -> str:
    m = ANS_RE.findall(text or "")
    if m:
        return m[-1].strip().strip("`").strip()
    lines = (text or "").strip().splitlines()
    return lines[-1].strip() if lines else ""
