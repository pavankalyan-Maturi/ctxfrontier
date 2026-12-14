"""W3 Multi-hop QA over a fictional knowledge base (documents = size).

Each question needs a 2- or 3-hop chain person -> company -> city (-> river).
Only the first hop's entity appears in the question, so a single lexical
retrieval tends to miss later hops: this is what separates top-k RAG from an
index the model can navigate (H7). All entities are invented (contamination-free).
"""
from __future__ import annotations

import random

from ..store import Unit
from ..types import Item
from .base import SPLIT_SEED, Workload, fake_name, person

TOPICS = ["festival", "bridge", "library", "market", "railway", "observatory", "harbour", "guild"]


class MultiHop(Workload):
    name = "w3_multihop"
    description = "2-3 hop questions over a fictional knowledge base (docs = size)"
    size_label = "docs"

    def items(self, split: str, size: int, n: int) -> list[Item]:
        rng = random.Random(SPLIT_SEED[split] * 11 + size)
        docs: list[Unit] = []
        chains = []
        n_chains = max(n, size // 8)
        for c in range(n_chains):
            p, co, city, river = person(rng), fake_name(rng, 3) + " Works", fake_name(rng, 3), fake_name(rng) + " River"
            yr = rng.randint(1890, 2015)
            ids = [f"d{len(docs) + i:04d}" for i in range(3)]
            docs += [
                Unit(ids[0], f"{p} is an engineer who founded {co} in {yr}. {p} later retired to the coast.", "doc", p),
                Unit(ids[1], f"{co} is a manufacturer headquartered in {city}. It employs about {rng.randint(40, 900)} people.", "doc", co),
                Unit(ids[2], f"{city} is a mid-sized town. The {river} runs through {city} and floods most springs.", "doc", city),
            ]
            chains.append((p, co, city, river, ids))
        while len(docs) < size:
            a, t = fake_name(rng, 3), rng.choice(TOPICS)
            docs.append(Unit(f"d{len(docs):04d}", f"The {a} {t} opened in {rng.randint(1800, 2020)} and is known for "
                                                  f"its {rng.choice(['stone arches', 'night lanterns', 'old maps', 'copper roof'])}.",
                             "doc", f"{a} {t}"))
        docs = docs[:max(size, 3 * n)]
        order = list(range(len(docs)))
        rng.shuffle(order)
        docs = [docs[i] for i in order]
        out = []
        for j in range(n):
            p, co, city, river, ids = chains[j]
            hops = 2 + (j % 2)
            if hops == 2:
                q, gold, ev, path = f"In which town is the company founded by {p} headquartered?", city, \
                    [f"founded {co}", f"{co} is a manufacturer headquartered in {city}"], ids[:2]
            else:
                q, gold, ev, path = f"Which river runs through the town where the company founded by {p} is headquartered?", \
                    river, [f"founded {co}", f"headquartered in {city}", f"The {river} runs through {city}"], ids
            out.append(Item(
                item_id=f"w3-{split}-{size}-{j}", workload=self.name, question=q, gold=gold,
                context={"units": docs}, params={"size": size, "hops": hops},
                oracle={"final": {"emit": f"ANSWER: {gold}", "evidence": ev, "wrong": "ANSWER: UNKNOWN"},
                        "nav": [f"FETCH: {d}" for d in path]}))
        return out
