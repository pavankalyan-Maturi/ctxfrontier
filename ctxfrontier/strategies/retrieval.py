from __future__ import annotations

import re

from ..store import AnswerGen, AnswerSpec, ContextStore, Request, Unit
from ..textutil import BM25, sentences, toks
from .basic import render


class Rag(ContextStore):
    """Vanilla lexical RAG: BM25 top-k units (arg k, default 8). Units keep their
    original order in the prompt."""
    name = "rag"

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        k = int(self.arg or 8)
        bm = BM25([u.title + " " + u.text + " " + " ".join(map(str, u.meta.values())) if u.kind == "row"
                   else u.title + " " + u.text for u in self.units])
        idx = sorted(bm.top(question, k))
        resp = yield self.final_request(render([self.units[i] for i in idx], "csv"), question, spec)
        return resp.text


def _extractive_summary(text: str, n: int = 2) -> str:
    """Pick the n sentences with the highest mean IDF-free term overlap with the rest."""
    ss = sentences(text)
    if len(ss) <= n:
        return " ".join(ss)
    bag = [set(toks(s)) for s in ss]
    score = [sum(len(b & o) for o in bag if o is not b) / (1 + len(b)) for b in bag]
    keep = sorted(sorted(range(len(ss)), key=lambda i: -score[i])[:n])
    return " ".join(ss[i] for i in keep)


class Hierarchical(ContextStore):
    """RAPTOR-style two-level tree, built WITHOUT an LLM (extractive summaries):
    units are grouped in blocks of g (arg, default 6); each block gets a summary
    node. Query: BM25 over summaries + leaves, pick the top 2 blocks, include
    their summaries and raw units. A cheap, deterministic stand-in for RAPTOR,
    not a reproduction of it."""
    name = "hier"
    workloads = ("w2_support", "w3_multihop", "w4_agent")

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        g = int(self.arg or 6)
        blocks = [self.units[i:i + g] for i in range(0, len(self.units), g)]
        summ = [_extractive_summary(" ".join(u.text for u in b)) for b in blocks]
        bm = BM25([s + " " + " ".join(u.title + " " + u.text for u in b) for s, b in zip(summ, blocks)])
        top = sorted(bm.top(question, 2))
        overview = "\n".join(f"(block {i}) {s}" for i, s in enumerate(summ))
        detail = "\n\n".join(render(blocks[i], "csv") for i in top)
        ctx = f"Overview of all blocks:\n{overview}\n\nDetailed blocks:\n{detail}"
        resp = yield self.final_request(ctx, question, spec)
        return resp.text


FETCH_RE = re.compile(r"FETCH:\s*([\w\-, ]+)", re.IGNORECASE)


class TocFetch(ContextStore):
    """Agent-navigable index: the model sees a table of contents (id + title +
    first line) and may FETCH up to 4 units per round, for up to `arg` rounds
    (default 3), before answering. Trades extra round-trips for fewer tokens."""
    name = "toc"
    workloads = ("w2_support", "w3_multihop", "w4_agent")

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        rounds = int(self.arg or 3)
        by_id = {u.uid: u for u in self.units}
        toc = "\n".join(f"{u.uid} | {u.title or u.kind} | {u.text.split(chr(10))[0][:60]}" for u in self.units)
        fetched: list[Unit] = []
        nav = spec.oracle.get("nav", [])
        for r in range(rounds + 1):
            body = "\n\n".join(f"[{u.uid}] {u.title}: {u.text}" for u in fetched) or "(nothing fetched yet)"
            last = r == rounds
            instr = (spec.instructions if last else
                     "You may either fetch more entries or answer. To fetch, reply with a single line "
                     "`FETCH: <id>, <id>` (at most 4 ids, from the index). To answer, follow these rules: "
                     + spec.instructions)
            o = {"emit": nav[r], "evidence": []} if r < len(nav) else spec.oracle.get("final", {})
            req = Request(system="You are a precise assistant that navigates an index.",
                          messages=[{"role": "user", "content":
                                     f"<index>\n{toc}\n</index>\n\n<fetched>\n{body}\n</fetched>\n\n"
                                     f"{question}\n\n{instr}"}],
                          max_tokens=spec.max_tokens, meta={"oracle": o, "stage": f"nav{r}", "item_id": spec.item_id})
            resp = yield req
            m = FETCH_RE.search(resp.text or "")
            if last or not m or "ANSWER:" in (resp.text or "").upper():
                return resp.text
            for uid in [x.strip() for x in m.group(1).split(",")][:4]:
                if uid in by_id and by_id[uid] not in fetched:
                    fetched.append(by_id[uid])
        return ""  # pragma: no cover
