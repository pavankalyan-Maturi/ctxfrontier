"""Small deterministic text utilities (BM25, tokenization, sentence scoring).
Pure Python so the benchmark needs no local models."""
from __future__ import annotations

import math
import re
from collections import Counter

WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
STOP = set("""a an the of to in on for and or is are was were be been with by at from as that this
these those it its which who whom what when where how did does do has have had i you we they he she
my your our their me us them not no yes please can could would should will""".split())


def toks(s: str) -> list[str]:
    return [w.lower().strip(".") for w in WORD.findall(s) if w.lower() not in STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.2, b: float = 0.75):
        self.docs = [toks(d) for d in docs]
        self.n = len(docs)
        self.avg = sum(map(len, self.docs)) / max(1, self.n)
        df = Counter()
        for d in self.docs:
            df.update(set(d))
        self.idf = {t: math.log(1 + (self.n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.tf = [Counter(d) for d in self.docs]
        self.k1, self.b = k1, b

    def scores(self, query: str) -> list[float]:
        q = toks(query)
        out = []
        for tf, d in zip(self.tf, self.docs):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out.append(s)
        return out

    def top(self, query: str, k: int) -> list[int]:
        sc = self.scores(query)
        return sorted(range(self.n), key=lambda i: (-sc[i], i))[:k]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p for p in (x.strip() for x in parts) if p]
