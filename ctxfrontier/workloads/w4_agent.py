"""W4 Multi-turn tool agent (steps = size).

A scripted inventory agent calls tools (get_stock, move_stock, get_price) for N
steps. Tool results are JSON and later results SUPERSEDE earlier ones for the
same SKU, so the agent must track current state, not the first value it saw.
Probe: at the last step, ask for the current value of one slot. Structured
units carry `meta['slots']` so the typed-slots strategy can keep a state table.
"""
from __future__ import annotations

import json
import random

from ..store import Unit
from ..types import Item
from .base import SPLIT_SEED, Workload, fake_name

WH = ["north", "south", "east", "dock"]


class ToolAgent(Workload):
    name = "w4_agent"
    description = "Scripted multi-turn inventory agent with superseding tool results (steps = size)"
    size_label = "steps"

    def items(self, split: str, size: int, n: int) -> list[Item]:
        out = []
        for j in range(n):
            rng = random.Random(SPLIT_SEED[split] * 13 + size * 17 + j)
            skus = [f"SKU-{fake_name(rng).upper()}{rng.randint(10, 99)}" for _ in range(6)]
            state: dict[str, dict] = {}
            last_step: dict[str, int] = {}
            units: list[Unit] = []
            for s in range(size):
                sku = rng.choice(skus)
                st = state.setdefault(sku, {"stock": rng.randint(0, 500), "warehouse": rng.choice(WH),
                                            "price": round(rng.uniform(2, 90), 2)})
                tool = rng.choice(["get_stock", "move_stock", "get_price", "get_stock"])
                if tool == "move_stock":
                    st["warehouse"] = rng.choice([w for w in WH if w != st["warehouse"]])
                    st["stock"] = max(0, st["stock"] + rng.randint(-40, 40))
                elif tool == "get_price":
                    st["price"] = round(st["price"] * rng.uniform(0.9, 1.1), 2)
                else:
                    st["stock"] = max(0, st["stock"] + rng.randint(-25, 25))
                result = {"sku": sku, **st}
                thought = rng.choice(["Checking inventory before the reorder.", "Verifying after the transfer.",
                                      "Customer asked about availability.", "Routine reconciliation."])
                units.append(Unit(uid=f"s{s:03d}", kind="tool", title=tool,
                                  text=f"thought: {thought}\ncall: {tool}({sku!r})\nresult: {json.dumps(result)}",
                                  meta={"slots": {f"{k}[{sku}]": str(v) for k, v in st.items()}}))
                last_step[sku] = s
            sku = max(last_step, key=lambda k: (last_step[k] < size * 0.6, -last_step[k]))  # prefer a stale-ish SKU
            field = ["stock", "warehouse", "price"][j % 3]
            gold = state[sku][field]
            raw = json.dumps({"sku": sku, **state[sku]})
            q = f"What is the current {field} of {sku}?"
            out.append(Item(
                item_id=f"w4-{split}-{size}-{j}", workload=self.name, question=q, gold=gold,
                context={"units": units},
                params={"size": size, "field": field, "last_update_depth": last_step[sku] / size},
                oracle={"final": {"emit": f"ANSWER: {gold}", "evidence": [[raw, f"{field}[{sku}] = {gold}"]],
                                  "wrong": "ANSWER: UNKNOWN"},
                        "nav": [f"FETCH: s{last_step[sku]:03d}"]}))
        return out
