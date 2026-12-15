from __future__ import annotations

import json
import re

from ..formats import execute_dsl, schema_card
from ..store import AnswerGen, AnswerSpec, ContextStore, Request

DSL_HELP = """Write ONE query in this JSON language; the harness executes it on the full table:
{"filter": [[column, op, value], ...], "agg": AGG, "column": COL, "by": GROUP_COL}
- op: one of == != > >= < <=   (strings compare exactly)
- agg: "value" (column of the single matching row), "count", "sum" (of column),
  "list" (sorted values of column over matching rows), "argmax_sum" (group rows by `by`,
  sum `column`, return the group with the largest sum)
Reply with a single line: QUERY: <json>"""

OPEN_HELP = """If the question cannot be expressed as ONE query in this language, do not write a query.
Instead reply with a single line `ANSWER: <your best answer from the schema card>`, or
`ANSWER: CANNOT_ANSWER` if the schema card does not hold enough information."""

QUERY_RE = re.compile(r"QUERY:\s*(\{.*\})", re.DOTALL)
ANSWER_RE = re.compile(r"ANSWER:\s*(.+)")


class SchemaCard(ContextStore):
    """Tabular QA without rows in context: the model sees a schema/statistics card
    and writes a query in a tiny JSON DSL that the harness executes (a sandboxed
    stand-in for code execution). One model call; the executed result is the answer.

    `schema:open` (out-of-DSL test) also tells the model what to do when the question
    cannot be written as one query: answer from the card, or say CANNOT_ANSWER. The
    harness never falls back to reading raw rows; a forced query is still executed.
    Plain `schema` keeps its original prompt, so earlier runs' cache keys are unchanged."""
    name = "schema"
    workloads = ("w1_tabular",)

    def answer(self, question: str, spec: AnswerSpec) -> AnswerGen:
        rows = [u.meta for u in self.units if u.kind == "row"]
        card = schema_card(rows)
        o = spec.oracle.get("dsl", {})
        req = Request(system="You are a precise data analyst.",
                      messages=[{"role": "user", "content": f"<schema>\n{card}\n</schema>\n\n{question}\n\n{DSL_HELP}"
                                 + (f"\n{OPEN_HELP}" if self.arg == "open" else "")}],
                      max_tokens=spec.equal_cap or 300, meta={"oracle": o, "stage": "dsl", "item_id": spec.item_id})
        resp = yield req
        m = QUERY_RE.search(resp.text or "")
        if not m:
            a = ANSWER_RE.search(resp.text or "") if self.arg == "open" else None
            # open mode: the model's own answer from the card (or CANNOT_ANSWER); never raw rows
            return f"ANSWER: {a.group(1).strip()}" if a else "ANSWER: INVALID_QUERY"
        try:
            q = json.loads(m.group(1).strip().splitlines()[0] if "\n" in m.group(1) else m.group(1))
            return f"ANSWER: {execute_dsl(rows, q)}"
        except Exception as e:     # invalid query = wrong answer, logged
            return f"ANSWER: INVALID_QUERY ({type(e).__name__})"
