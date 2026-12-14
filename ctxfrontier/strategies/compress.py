from __future__ import annotations

import math
from collections import Counter

from ..store import AnswerGen, AnswerSpec, ContextStore
from ..textutil import sentences, toks
from ..types import approx_tokens
from .basic import render


class _Pruner(ContextStore):
    """LLMLingua-STYLE pruning without a small LM: score each sentence/line and
    keep the best until `ratio` (arg, default 0.3) of the original tokens remain,
    preserving order. This is a lexical heuristic stand-in, not LLMLingua."""
    query_aware = True

    def _score(self, sent: str, q: set[str], idf: dict[str, float]) -> float:
        t = toks(sent)
        if not t:
            return 0.0
        info = sum(idf.get(w, 0.0) for w in t) / len(t)          # self-information proxy
        if not self.query_aware:
            return info
        return info + 3.0 * len(q & set(t))

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        ratio = float(self.arg or 0.3)
        full = render(self.units, "csv")
        sents = sentences(full)
        df = Counter()
        for s in sents:
            df.update(set(toks(s)))
        n = len(sents)
        idf = {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}
        q = set(toks(question)) if self.query_aware else set()
        budget = ratio * approx_tokens(full)
        order = sorted(range(n), key=lambda i: -self._score(sents[i], q, idf))
        keep, used = set(), 0
        for i in order:
            c = approx_tokens(sents[i])
            if used + c > budget:
                continue
            keep.add(i)
            used += c
        ctx = "\n".join(sents[i] for i in sorted(keep))
        resp = yield self.final_request(ctx, question, spec)
        return resp.text


class Lingua(_Pruner):
    name = "lingua"
    workloads = ("w2_support", "w3_multihop", "w4_agent", "w5_handoff")


class LinguaQI(_Pruner):
    """Query-independent variant: same compressed text for every question on the
    same context, so the compressed prefix is cacheable (H6)."""
    name = "lingua_qi"
    workloads = ("w2_support", "w3_multihop", "w4_agent", "w5_handoff")
    query_aware = False

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        # identical to the parent but context goes in a cached system block
        gen = super().answer(question, spec)
        req = next(gen)
        ctx = req.messages[0]["content"].split("</context>")[0].replace("<context>\n", "")
        req2 = self.final_request(ctx, question, spec, cache_context=True)
        resp = yield req2
        try:
            gen.send(resp)
        except StopIteration:
            pass
        return resp.text
