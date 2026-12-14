# Adding a strategy

A strategy is a subclass of `ctxfrontier.store.ContextStore`. It owns the units an agent has seen and decides what to send when a question arrives. It never calls the API itself: its methods are generators that **yield** `Request` objects and receive `Response` objects, so the harness can batch, cache, price, time and log every call the same way for every strategy.

## The interface

| method | when it runs | default |
|---|---|---|
| `insert(unit)` | each unit the agent sees (row, turn, tool result, document, handoff) | append |
| `update(uid, text, meta)` | a unit changes | in-place |
| `evict(budget_tokens)` | the strategy wants to drop units | no-op |
| `compress()` | optional model-assisted compression (generator) | none |
| `answer(question, spec)` | **required**; yield one or more requests, return the answer text | — |
| `handoff()` | W5 only: what this agent passes to the next one (generator, returns text) | all units as text |

`Unit` has `uid`, `text`, `kind` (`row`, `turn`, `tool`, `doc`, `handoff`), `title` and `meta` (row dict, or `meta["slots"]` for structured state).

Use `self.final_request(context, question, spec)` to build the answering request; pass `cache_context=True` to put the context in a cached system block. `spec.instructions` and `spec.max_tokens` come from the workload and must be passed through unchanged, so every strategy answers under the same rules.

## Multi-call strategies

Yield as many requests as you need. Example: a strategy that first asks the model which units to read, then answers.

```python
from ctxfrontier.store import ContextStore, render_units

class AskThenRead(ContextStore):
    name = "askread"

    def answer(self, question, spec):
        index = "\n".join(f"{u.uid}: {u.title}" for u in self.units)
        pick = yield self.final_request(index, f"Which ids answer: {question}? List ids only.",
                                        spec, stage="nav")
        wanted = [u for u in self.units if u.uid in pick.text]
        resp = yield self.final_request(render_units(wanted), question, spec)
        return resp.text
```

Every yielded request is counted: tokens, cost, calls per question and latency all include the intermediate calls.

## Rules

- Do not read `spec.oracle` or `Request.meta`. They feed the mock backend only and are never sent to the API. `tests/test_workloads_strategies.py` checks that no oracle text reaches a prompt.
- Keep prompts under 100K tokens; the planner drops larger ones.
- If the strategy only makes sense for some workloads, set `workloads = ("w4_agent", ...)`.
- Deterministic code only (seeded if random), so cached runs reproduce.

## Register and run

1. Add the class to `REGISTRY` in `ctxfrontier/strategies/__init__.py`.
2. Add `"name:arg"` to a cell's `strategies` list in a config.
3. Run `python -m pytest -q` locally: the parametrised test runs every strategy on every workload it supports against the mock.
4. Run `python -m ctxfrontier plan configs/main_haiku.toml` to see what it adds to the cost.
5. Push, then run the `benchmark` workflow with the subset of workloads you changed.

Submit the frontier plots and `leaderboard.md` from the workflow artifact with your pull request.
