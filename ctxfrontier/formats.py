"""Table serializations (H1), the schema/statistics card and the query DSL executor."""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from typing import Any


def _fmt(v: Any) -> str:
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def render_table(rows: list[dict[str, Any]], fmt: str = "csv") -> str:
    if not rows:
        return ""
    cols = list(rows[0])
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([_fmt(r[c]) for c in cols])
        return buf.getvalue().rstrip("\n")
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, separators=(", ", ": "))
    if fmt == "md":
        head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols)
        return head + "\n" + "\n".join("| " + " | ".join(_fmt(r[c]) for c in cols) + " |" for r in rows)
    if fmt == "kv":
        return "\n".join("; ".join(f"{c}={_fmt(r[c])}" for c in cols) for r in rows)
    raise ValueError(f"unknown table format {fmt!r}")


def schema_card(rows: list[dict[str, Any]], max_distinct: int = 25) -> str:
    cols = list(rows[0])
    lines = [f"table: orders, rows: {len(rows)}", "columns:"]
    for c in cols:
        vals = [r[c] for r in rows]
        if all(isinstance(v, (int, float)) for v in vals):
            lines.append(f"- {c} ({'int' if all(isinstance(v, int) for v in vals) else 'float'}): "
                         f"min {_fmt(min(vals))}, max {_fmt(max(vals))}")
        else:
            d = sorted(set(map(str, vals)))
            if len(d) <= max_distinct:
                lines.append(f"- {c} (text): {len(d)} distinct values: {', '.join(d)}")
            else:
                lines.append(f"- {c} (text): {len(d)} distinct values, e.g. {', '.join(d[:3])}")
    lines.append("sample rows (csv):")
    lines.append(render_table(rows[:3], "csv"))
    return "\n".join(lines)


OPS = {"==": lambda a, b: str(a) == str(b) if isinstance(a, str) or isinstance(b, str) else a == b,
       "!=": lambda a, b: str(a) != str(b), ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
       "<": lambda a, b: a < b, "<=": lambda a, b: a <= b}


def execute_dsl(rows: list[dict[str, Any]], q: dict[str, Any]) -> str:
    sel = rows
    for col, op, val in q.get("filter", []):
        if op not in OPS:
            raise ValueError(f"bad op {op}")
        sel = [r for r in sel if col in r and OPS[op](r[col], val)]
    agg, col = q.get("agg"), q.get("column")
    if agg == "count":
        return str(len(sel))
    if agg == "sum":
        s = sum(r[col] for r in sel)
        return _fmt(round(s, 2)) if isinstance(s, float) else str(s)
    if agg == "value":
        if len(sel) != 1:
            raise ValueError(f"value expects 1 row, got {len(sel)}")
        return _fmt(sel[0][col])
    if agg == "list":
        return ", ".join(sorted(_fmt(r[col]) for r in sel))
    if agg == "argmax_sum":
        acc: dict[str, float] = defaultdict(float)
        for r in sel:
            acc[str(r[q["by"]])] += r[col]
        return max(sorted(acc), key=lambda k: acc[k]) if acc else ""
    raise ValueError(f"bad agg {agg}")
