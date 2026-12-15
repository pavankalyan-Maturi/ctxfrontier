"""W1 Tabular QA over a CSV-like orders table at growing sizes.

Synthetic, fictional, seeded (no contamination). Question types: lookup,
filtered count, filtered sum, group arg-max, and an ID-list question used for the
output-representation test (H5: answer with IDs vs restate the rows in prose).
Gold answers are computed by the same DSL executor the schema-card strategy uses.
"""
from __future__ import annotations

import json
import random
import re

from ..formats import execute_dsl
from ..store import AnswerSpec, Unit
from ..types import Item
from .base import SPLIT_SEED, Workload, fake_name, person

STATUS = ["placed", "shipped", "delivered", "returned", "cancelled"]
CATS = ["audio", "garden", "kitchen", "lighting", "office", "outdoor"]
IDS_RE = re.compile(r"O-\d{5}")
OUT_OF_DSL = ("median", "ratio", "either", "outlier")   # H2 out-of-DSL test


def make_table(rng: random.Random, n: int) -> list[dict]:
    cities = [fake_name(rng, 3) for _ in range(10)]
    customers = [person(rng) for _ in range(max(12, n // 6))]
    products = [(fake_name(rng) + " " + rng.choice(["Lamp", "Kettle", "Mic", "Chair", "Hose", "Tent", "Fan"]),
                 rng.choice(CATS)) for _ in range(30)]
    rows = []
    for i in range(n):
        p, cat = rng.choice(products)
        qty, price = rng.randint(1, 9), round(rng.uniform(5, 400), 2)
        rows.append({"order_id": f"O-{10000 + i}", "customer": rng.choice(customers), "city": rng.choice(cities),
                     "product": p, "category": cat, "qty": qty, "unit_price": price,
                     "total": round(qty * price, 2), "status": rng.choice(STATUS),
                     "order_date": f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"})
    return rows


class TabularQA(Workload):
    name = "w1_tabular"
    description = "Tabular QA over an orders table (rows = size)"
    size_label = "rows"

    def items(self, split: str, size: int, n: int, output_modes=("ids",),
              kinds=("lookup", "count", "sum", "argmax", "ids"), distinct: bool = False,
              max_tokens: int | None = None) -> list[Item]:
        """`distinct=True` re-draws a question already asked in this cell (up to 200
        tries) and skips the slot if none is left, so every item sends a different
        prompt. Off by default so earlier runs' items (and cached answers) are unchanged.
        `max_tokens` sets ONE output cap for every arm and output mode of the cell
        (schema card included); unset keeps the original per-arm caps."""
        rng = random.Random(SPLIT_SEED[split] + size)
        rows = make_table(rng, size)
        units = [Unit(uid=r["order_id"], text="", kind="row", meta=r) for r in rows]
        items = []
        kinds = list(kinds)
        asked: set[str] = set()
        for j in range(n):
            kind = kinds[j % len(kinds)]
            q, dsl, ev_rows = self._question(rng, rows, kind)
            if distinct:
                tries = 0
                while q in asked and tries < 200:
                    q, dsl, ev_rows = self._question(rng, rows, kind)
                    tries += 1
                if q in asked:
                    continue
            asked.add(q)
            gold = dsl.pop("_gold") if "_gold" in dsl else execute_dsl(rows, dsl)
            modes = output_modes if kind == "ids" else ("plain",)
            for mode in modes:
                params = {"size": size, "qtype": kind, "output_mode": mode}
                if kind == "ids" and mode == "prose":
                    params["instructions"] = ("Answer using only the context. For each matching order, write one "
                                              "sentence restating ALL of its fields. Then end with a final line "
                                              "`ANSWER: <comma-separated order IDs>`.")
                    params["max_tokens"] = 2000
                    emit = "\n".join(f"Order {r['order_id']} by {r['customer']} in {r['city']}: {r['qty']} x "
                                     f"{r['product']} ({r['category']}) at {r['unit_price']}, total {r['total']}, "
                                     f"{r['status']} on {r['order_date']}." for r in ev_rows) + f"\nANSWER: {gold}"
                elif kind == "ids":
                    params["instructions"] = ("Answer using only the context. Reply with only a final line "
                                              "`ANSWER: <comma-separated order IDs>`.")
                    emit = f"ANSWER: {gold}"
                else:
                    emit = f"ANSWER: {gold}"
                if max_tokens:
                    params["max_tokens"] = params["equal_cap"] = int(max_tokens)
                ev = [r["order_id"] for r in ev_rows]
                items.append(Item(
                    item_id=f"w1-{split}-{size}-{j}-{mode}", workload=self.name, question=q, gold=gold,
                    context={"units": units}, params=params,
                    oracle={"final": {"emit": emit, "evidence": ev, "wrong": "ANSWER: 0"},
                            "dsl": {"emit": ("ANSWER: CANNOT_ANSWER" if kind in OUT_OF_DSL
                                             else "QUERY: " + json.dumps(dsl)), "evidence": [],
                                    "wrong": 'QUERY: {"agg": "count"}'}}))
        return items

    def _question(self, rng, rows, kind):
        r = rng.choice(rows)
        if kind == "lookup":
            dsl = {"filter": [["order_id", "==", r["order_id"]]], "agg": "value", "column": "status"}
            return f"What is the status of order {r['order_id']}?", dsl, [r]
        if kind == "count":
            dsl = {"filter": [["city", "==", r["city"]], ["status", "==", r["status"]]], "agg": "count"}
            ev = [x for x in rows if x["city"] == r["city"] and x["status"] == r["status"]]
            return f"How many orders from {r['city']} have status {r['status']}?", dsl, ev
        if kind == "sum":
            dsl = {"filter": [["city", "==", r["city"]], ["category", "==", r["category"]]], "agg": "sum", "column": "qty"}
            ev = [x for x in rows if x["city"] == r["city"] and x["category"] == r["category"]]
            return f"What is the total quantity ordered in category {r['category']} from {r['city']}?", dsl, ev
        if kind == "argmax":
            dsl = {"filter": [["city", "==", r["city"]]], "agg": "argmax_sum", "column": "total", "by": "customer"}
            ev = [x for x in rows if x["city"] == r["city"]]
            return (f"Among orders from {r['city']}, which customer has the largest sum of the total column?",
                    dsl, ev)
        if kind in OUT_OF_DSL:
            return self._out_of_dsl(rng, rows, kind, r)
        dsl = {"filter": [["customer", "==", r["customer"]]], "agg": "list", "column": "order_id"}
        ev = [x for x in rows if x["customer"] == r["customer"]]
        return f"Which orders were placed by {r['customer']}? Give their order IDs.", dsl, ev

    @staticmethod
    def _out_of_dsl(rng, rows, kind, r):
        """Questions the schema arm's query language cannot express in one query.
        Gold is computed here in Python; the returned 'dsl' only carries it (`_gold`)."""
        city = [x for x in rows if x["city"] == r["city"]]
        if kind == "median":
            v = sorted(x["unit_price"] for x in city)
            m = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
            return (f"What is the median unit_price of orders from {r['city']}? Give the number rounded to 2 decimals.",
                    {"_gold": f"{m:.2f}"}, city)
        if kind == "ratio":
            k = sum(x["status"] == r["status"] for x in city)
            return (f"What percentage of orders from {r['city']} have status {r['status']}? "
                    "Give the number rounded to 1 decimal place, without the % sign.",
                    {"_gold": f"{100 * k / len(city):.1f}"}, city)
        if kind == "either":       # a two-column OR condition; the DSL only ANDs filters
            ev = [x for x in city if x["status"] == r["status"] or x["category"] == r["category"]]
            return (f"How many orders from {r['city']} have status {r['status']} OR category {r['category']} "
                    "(or both)?", {"_gold": str(len(ev))}, ev)
        # outlier: absolute deviation from a mean is not an aggregate the DSL has
        mean = sum(x["total"] for x in city) / len(city)
        o = max(city, key=lambda x: (abs(x["total"] - mean), x["order_id"]))
        return (f"Which order from {r['city']} has the total furthest from the average total of orders from "
                f"{r['city']}? Give its order ID.", {"_gold": o["order_id"]}, [o])

    def score(self, answer: str, gold) -> float:
        if "O-" in str(gold):
            return float(set(IDS_RE.findall(answer)) == set(IDS_RE.findall(str(gold))))
        return super().score(answer, gold)


AnswerSpec  # re-export guard for linters
