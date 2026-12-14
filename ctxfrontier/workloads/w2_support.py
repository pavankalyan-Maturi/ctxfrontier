"""W2 Long real-time support chat (turns = size) with a TTFT budget.

A customer and an agent talk for N turns. Customer facts (order id, address,
plan, phone, issue) are stated at fixed depths; some are later UPDATED, so the
correct answer is the newest value. Probes are asked at the end. Each item also
carries `slo_ttft_s`: in latency mode a strategy "meets the SLO" only if its time
to first answer token is under budget, which is what a streaming support product
needs.
"""
from __future__ import annotations

import random

from ..store import Unit
from ..types import Item
from .base import SPLIT_SEED, Workload, fake_name, person

FILLER_C = ["Thanks, one sec.", "Ok, I see.", "Hmm, it still says pending on my side.",
            "Can you check again?", "That's odd, it worked last month.", "Sure, go ahead.",
            "I tried restarting the app already.", "Is there any update?"]
FILLER_A = ["Let me look into that for you.", "Thanks for waiting, still checking.",
            "I can see your account now.", "Could you confirm you're on the latest app version?",
            "I've escalated a ticket internally.", "Our system shows a sync delay today.",
            "Noted, I'll add that to the case.", "Understood."]


class SupportChat(Workload):
    name = "w2_support"
    description = "Long customer-support chat with updated facts and a TTFT budget (turns = size)"
    size_label = "turns"
    slo_ttft_s = 1.5

    def _facts(self, rng):
        street = lambda: f"{rng.randint(10, 999)} {fake_name(rng)} {rng.choice(['Lane', 'Road', 'Street', 'Way'])}"
        return {
            "order id": (f"QX-{rng.randint(100000, 999999)}", None),
            "shipping address": (street(), street()),
            "plan": (rng.choice(["Basic", "Plus"]), rng.choice(["Pro", "Family"])),
            "phone": (f"+1-555-{rng.randint(1000, 9999)}", None),
            "device": (f"{fake_name(rng)} {rng.randint(2, 9)}", None),
        }

    def items(self, split: str, size: int, n: int) -> list[Item]:
        out = []
        for j in range(n):
            rng = random.Random(SPLIT_SEED[split] * 7 + size * 31 + j)
            name = person(rng)
            facts = self._facts(rng)
            keys = list(facts)
            # facts are stated on distinct customer (even) turns: first mentions in the
            # first ~35% of the chat, updates in the 40-85% band
            even = lambda a, b: [t for t in range(max(2, a), max(a + 2, b)) if t % 2 == 0]
            early = rng.sample(even(2, int(size * 0.35) + 2), k=len(keys)) if len(even(2, int(size * 0.35) + 2)) >= len(keys) \
                else rng.sample(even(2, size), k=len(keys))
            first_at = dict(zip(keys, early))
            upd_keys = [k for k, (_, new) in facts.items() if new]
            pool = [t for t in even(int(size * 0.4), int(size * 0.85) + 2) if t not in early and t < size]
            if len(pool) < len(upd_keys):
                pool = [t for t in even(2, size) if t not in early]
            upd_at = dict(zip(upd_keys, sorted(rng.sample(pool, k=len(upd_keys)))))
            for k in upd_keys:                       # an update must come after the first mention
                if upd_at[k] < first_at[k]:
                    first_at[k], upd_at[k] = upd_at[k], first_at[k]
            turns: list[Unit] = []
            for t in range(size):
                cust = t % 2 == 0
                text = rng.choice(FILLER_C if cust else FILLER_A)
                for k in keys:
                    if first_at[k] == t:
                        text = f"My {k} is {facts[k][0]}."
                    if upd_at.get(k) == t:
                        text = f"Update: please change my {k} to {facts[k][1]}, the old one is no longer valid."
                speaker = "customer" if cust else "agent"
                turns.append(Unit(uid=f"t{t:03d}", text=text, kind="turn", title=speaker))
            k = keys[j % len(keys)]
            gold = facts[k][1] or facts[k][0]
            q = f"What is {name.split()[0]}'s current {k}? (The customer's name is {name}.)"
            turns[0].text = f"Hi, I'm {name}. " + turns[0].text
            ev_uid = f"t{(upd_at.get(k) if facts[k][1] else first_at[k]):03d}"
            out.append(Item(
                item_id=f"w2-{split}-{size}-{j}", workload=self.name, question=q, gold=gold,
                context={"units": turns},
                params={"size": size, "fact": k, "updated": bool(facts[k][1]), "slo_ttft_s": self.slo_ttft_s,
                        "fact_depth": int(ev_uid[1:]) / size},
                oracle={"final": {"emit": f"ANSWER: {gold}", "evidence": [gold],
                                  "fallback": f"ANSWER: {facts[k][0] if facts[k][1] else 'UNKNOWN'}",
                                  "wrong": "ANSWER: UNKNOWN"},
                        "nav": [f"FETCH: {ev_uid}"]}))
        return out
