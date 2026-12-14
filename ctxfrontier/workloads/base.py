from __future__ import annotations

import random
import re
from typing import Any

from ..store import AnswerGen, AnswerSpec, Unit
from ..strategies import make_strategy
from ..types import Item

SPLIT_SEED = {"dev": 1000, "test": 2000}

SYL = ["ka", "lo", "mir", "ven", "tal", "osh", "rin", "dra", "bel", "qua", "zen", "por", "fey", "lum",
       "tor", "sab", "nix", "har", "wel", "dun", "cor", "ix", "vel", "mo", "ra", "sen", "tiv", "gal"]


def fake_name(rng: random.Random, parts: int = 2) -> str:
    return "".join(rng.choice(SYL) for _ in range(parts)).capitalize()


def person(rng: random.Random) -> str:
    return f"{fake_name(rng)} {fake_name(rng, 3)}"


class Workload:
    name = "base"
    description = ""
    size_label = "size"

    def items(self, split: str, size: int, n: int) -> list[Item]:
        raise NotImplementedError

    def episode(self, item: Item, strategy: str) -> AnswerGen:
        """Default driver: build one store from the item's units, then answer."""
        store = make_strategy(strategy)
        for u in item.context["units"]:
            store.insert(Unit(**u) if isinstance(u, dict) else u)
        spec = AnswerSpec(oracle=item.oracle, item_id=item.item_id,
                          instructions=item.params.get("instructions", AnswerSpec().instructions),
                          max_tokens=item.params.get("max_tokens", 400),
                          equal_cap=item.params.get("equal_cap"))
        return (yield from store.answer(item.question, spec))

    # ---- scoring ------------------------------------------------------------
    @staticmethod
    def norm(s: Any) -> str:
        s = str(s).strip().lower().replace("$", "").replace(",", "")
        s = re.sub(r"[\s`*\"'.]+$", "", s)
        return re.sub(r"^[\s`*\"']+", "", s)

    def score(self, answer: str, gold: Any) -> float:
        """Exact match after normalisation; numbers within 0.01; otherwise the gold
        string may appear inside a SHORT answer (<= max(3x, +40 chars)), which forgives
        'The town is X' without rewarding answers that dump the whole context."""
        a, g = self.norm(answer), self.norm(gold)
        if not a:
            return 0.0
        try:
            return float(abs(float(a) - float(g)) <= 0.011)
        except ValueError:
            pass
        if a == g:
            return 1.0
        return float(g in a and len(a) <= max(3 * len(g), len(g) + 40))
