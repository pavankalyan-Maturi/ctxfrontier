"""W5 Multi-agent handoff chain A -> B -> C (facts per agent = size).

Agent A (intake) talks to the customer, agent B (diagnostics) runs tools, agent
C (resolution) must answer using facts from both. Each agent sees only what the
previous agent handed over (via the strategy's `handoff()`), plus its own
material. The representation of the handoff (full transcript, LLM summary,
typed JSON slots, pruned text, window) is the variable.
"""
from __future__ import annotations

import json
import random

from ..store import AnswerSpec, Unit
from ..strategies import make_strategy
from ..types import Item
from .base import SPLIT_SEED, Workload, fake_name, person

FILL = ["The customer sounds frustrated but polite.", "Waiting on a reply.", "Checked the knowledge base, nothing new.",
        "Customer confirmed they are still on the line.", "Logged a note on the case."]


class Handoff(Workload):
    name = "w5_handoff"
    description = "Three-agent handoff chain; questions need facts from earlier agents (noise turns per agent = size)"
    size_label = "turns_per_agent"

    def items(self, split: str, size: int, n: int) -> list[Item]:
        out = []
        for j in range(n):
            rng = random.Random(SPLIT_SEED[split] * 19 + size * 23 + j)
            name = person(rng)
            facts_a = {"account_id": f"AC-{rng.randint(10000, 99999)}",
                       "refund_amount": f"{rng.randint(12, 480)}.{rng.randint(10, 99)}",
                       "callback_time": f"{rng.randint(8, 18)}:{rng.choice(['00', '15', '30', '45'])}"}
            facts_b = {"error_code": f"E{rng.randint(100, 999)}", "firmware": f"{rng.randint(1, 9)}.{rng.randint(0, 20)}.{rng.randint(0, 9)}",
                       "root_cause": rng.choice(["expired token", "corrupt cache", "billing mismatch", "region lock"])}
            say_a = {"account_id": "My account id is {v}.", "refund_amount": "I'd like a refund of {v} dollars.",
                     "callback_time": "Please call me back at {v}."}
            say_b = {"error_code": "diag(): error code {v}", "firmware": "device_info(): firmware {v}",
                     "root_cause": "analysis: root cause is {v}"}

            def seq(facts, say, prefix, kind):
                units = [Unit(f"{prefix}{i:02d}", rng.choice(FILL), kind, prefix) for i in range(size)]
                for k, v in facts.items():
                    i = rng.randrange(size)
                    units[i] = Unit(units[i].uid, say[k].format(v=v), kind, prefix, {"slots": {k: v}})
                return units

            a_units = seq(facts_a, say_a, "A", "turn")
            a_units[0] = Unit("A00", f"Customer {name} opened a chat. " + a_units[0].text, "turn", "A", a_units[0].meta)
            b_units = seq(facts_b, say_b, "B", "tool")
            c_units = [Unit(f"C{i:02d}", rng.choice(FILL), "turn", "C") for i in range(max(2, size // 2))]
            src, k = [("A", "refund_amount"), ("B", "root_cause"), ("A", "callback_time"), ("B", "error_code")][j % 4]
            gold = (facts_a if src == "A" else facts_b)[k]
            raw = (say_a if src == "A" else say_b)[k].format(v=gold)
            q = {"refund_amount": "How much refund (in dollars) did the customer ask for?",
                 "root_cause": "What root cause did diagnostics find?",
                 "callback_time": "At what time did the customer ask to be called back?",
                 "error_code": "Which error code did diagnostics report?"}[k]
            out.append(Item(
                item_id=f"w5-{split}-{size}-{j}", workload=self.name, question=q, gold=gold,
                context={"stages": [a_units, b_units, c_units]},
                params={"size": size, "source_agent": src, "fact": k},
                oracle={"final": {"emit": f"ANSWER: {gold}", "evidence": [[raw, f'"{k}": "{gold}"', f"{k} = {gold}"]],
                                  "wrong": "ANSWER: UNKNOWN"}}))
        return out

    def episode(self, item: Item, strategy: str):
        spec = AnswerSpec(oracle=item.oracle, item_id=item.item_id)
        carried: Unit | None = None
        for stage, units in enumerate(item.context["stages"]):
            store = make_strategy(strategy)
            if carried:
                store.insert(carried)
            for u in units:
                store.insert(u)
            if stage < 2:
                # handoff() may call the model (e.g. summary); give it the item's oracle via a spec
                gen = store.handoff()
                if hasattr(store, "_fold"):
                    gen = _handoff_with_spec(store, spec)
                text = yield from gen
                try:
                    slots = json.loads(text)
                    meta = {"slots": slots} if isinstance(slots, dict) else {}
                except (TypeError, ValueError):
                    meta = {}
                carried = Unit(f"H{stage}", text, "handoff", f"handoff from agent {'AB'[stage]}", meta)
        return (yield from store.answer(item.question, spec))


def _handoff_with_spec(store, spec):
    from ..store import render_units
    recent = yield from store._fold(spec)
    return f"Memory:\n{store.summary}\n\nRecent:\n{render_units(recent)}"
