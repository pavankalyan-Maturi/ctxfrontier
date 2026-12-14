# CtxFrontier

**A YCSB-style benchmark for agent context.** CtxFrontier holds the agent workload fixed and varies only how the context is represented, then measures three things together:

1. **Size**: input tokens sent (and output tokens produced),
2. **Latency**: time to first token (TTFT) and end-to-end time, reported separately,
3. **Quality**: exact-match accuracy with Wilson 95% intervals.

It reports a Pareto frontier per workload, so the answer to "which context strategy is best?" becomes "which strategies are not dominated, at what size, on which kind of work".

> **Status: no real results yet.** Everything under `results/mock_pilot/` comes from a deterministic mock backend and tests the harness only. Real numbers appear once you run the `benchmark` workflow (below). The leaderboard is pending.

## Leaderboard

| workload | best strategy | accuracy | input tokens | frontier area |
|---|---|---|---|---|
| W1 tabular QA | pending | pending | pending | pending |
| W2 support chat | pending | pending | pending | pending |
| W3 multi-hop docs | pending | pending | pending | pending |
| W4 tool-using agent | pending | pending | pending | pending |
| W5 multi-agent handoff | pending | pending | pending | pending |

After a real run, the workflow's `report` artifact contains `leaderboard.md`, `report.md` (with hypothesis verdicts), `summary.json` and the plots. Paste `leaderboard.md` here.

## What is measured

| id | workload | size axis | what makes it hard |
|---|---|---|---|
| W1 | Tabular QA over an orders table | rows: 50 / 200 / 800 / 2,000 | lookups, counts, sums, argmax, list-of-IDs answers |
| W2 | Customer-support chat | turns: 20 / 60 / 150 | facts stated early, then updated later; ask for the current value |
| W3 | Multi-hop over documents | docs: 50 / 200 / 600 | 2- and 3-hop chains among distractors |
| W4 | Tool-using inventory agent | steps: 10 / 25 / 50 / 100 | tool results that are later superseded |
| W5 | Three-agent handoff | turns per agent: 6 / 20 / 60 | facts must survive two handoffs |

W6 (coding agent) is designed but not built; see `docs/WORKLOADS.md`.

Strategies (each is a `ContextStore`):

| strategy | idea | CS analogy |
|---|---|---|
| `full:{csv,json,md,kv}` | everything, in a chosen table format | full table scan |
| `window:N` | most recent N tokens | sliding window / LRU |
| `cache` | full context in a cached prefix, question last | prefix cache |
| `rag:k` | top-k BM25 chunks | secondary index |
| `hier` | two-level BM25 (cluster then chunk), a lexical stand-in for RAPTOR-style trees | B-tree |
| `toc` | the model reads an index and fetches units by id | index + pointer chase |
| `lingua:r`, `lingua_qi:r` | keep ratio r of tokens, query-aware or query-independent (a lexical stand-in for LLMLingua) | lossy compression |
| `summary:k` | rolling LLM summary every k units | log compaction |
| `typed` | typed key/value state slots, newest value wins | materialized view |
| `schema` | schema card plus a harness-executed query (W1) | query planner + code |

Answers can be requested as `ids` (return order IDs) or `prose` (restate rows), to measure output-side cost.

## Quickstart (local, mock backend, no key, no spend)

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ctxfrontier run configs/smoke_mock.toml --backend mock --out results/smoke
python -m ctxfrontier report results/smoke/* --out results/smoke/report
```

Real runs go through GitHub Actions only (next section), so the key never sits on a laptop.

## Running the real benchmark on GitHub Actions

### 1. Add the secret

In the GitHub repository: **Settings → Secrets and variables → Actions → New repository secret**.

- Name: `BENCH_ANTHROPIC_KEY`
- Value: your Anthropic API key

Nothing else reads a key. The harness passes it explicitly to the client (`anthropic.Anthropic(api_key=...)`) and never reads `ANTHROPIC_API_KEY`. Workflows never print it, and a unit test (`tests/test_secrets.py`) fails if a workflow echoes it or if a key-shaped string appears in the repo. Only the `smoke` and `benchmark` workflows can see the secret, and only in the step that calls the API.

### 2. Run the workflows (Actions tab → pick a workflow → Run workflow)

| order | workflow | inputs | what it does | estimated cost |
|---|---|---|---|---|
| auto | `tests` | none (runs on every push) | unit tests plus an end-to-end mock run; no secrets | $0 |
| 1 | `smoke` | none | one tiny `claude-haiku-5-5` call to check the key works | < $0.001 |
| 2 | `benchmark` | `config=main_haiku` | quality run, Batch API, 5 workloads; H2 gets 400 items at 2,000 rows and H5 gets 160 paired items, other cells 24–30 items | ≈ $2.03 (upper bound $2.87) |
| 3 | `benchmark` | `config=latency_haiku` | sequential streaming calls for TTFT and latency, weighted to H5 (30 pairs) and H2 | ≈ $0.27 (upper bound $0.38) |
| 4 | `benchmark` | `config=check_sonnet` | about 90 calls on `claude-sonnet-5-5` to check the Haiku ordering on H2, H5 and H4 | ≈ $0.50 (upper bound $0.75) |

Total ≈ $2.80, upper bound ≈ $4.00, which stays under the $4.50 auto-stop. Estimates come from `ctxfrontier plan`, which dry-runs every episode on the mock and prices it at list rates, Batch 50% discount included. Run `benchmark` with `dry_run=true` first to see the plan without spending.

`benchmark` inputs:

- `config`: `main_haiku`, `latency_haiku` or `check_sonnet` (files in `configs/`).
- `workloads`: `all`, or a comma list such as `w1_tabular,w3_multihop`.
- `budget`: auto-stop in USD, default `4.50`. Values above 4.50 are clamped to 4.50.
- `dry_run`: print the plan and cost estimate only.

### Headline hypotheses and sample sizes

Two of the eight pre-registered hypotheses get most of the budget, because neither close 2026 benchmark covers them: H2 (a schema card plus a harness-run query against pasting 2,000 raw rows) and H5 (answering with IDs against restating rows). The sizes are chosen so the two arms' 95% intervals separate **if** the true effect is at least as large as assumed (H2: a 10-point accuracy gap at any accuracy level, which needs 400 items in the hardest case, 0.45 against 0.55; H5: prose at least 5× the output tokens). If the real effect is smaller, the intervals can overlap, and the report says so. Repeats are averaged per item before any interval is computed. The reasoning is in `paper/positioning.md`.

### 3. Budget and caching

- Spend is tracked in one ledger (`ledger-anthropic.jsonl`) that is shared by `smoke` and every `benchmark` run through `actions/cache`. The auto-stop applies to the **cumulative** spend across runs, not per run.
- Before each call the runner reserves a pessimistic upper bound (input × 1.3 plus the full `max_tokens`), so it stops before the limit, not after. Episodes that could not run are marked `budget_stop` in the logs.
- Responses are cached on disk keyed by request, model and settings. Re-running a workflow serves cached responses at $0.
- The plan drops the most expensive cells first if the estimate does not fit the remaining budget.
- Runs share a concurrency group, so two spending workflows never run at once.

### 4. Artifacts

Each `benchmark` run uploads:

- `report/`: `report.md`, `leaderboard.md`, `summary.json`, plots (`frontier_*.png`, `acc_vs_size_*.png`),
- the raw logs: `calls.jsonl` (one line per API call, with usage and timings), `outcomes.jsonl` (one line per episode), `run_meta.json`,
- the ledger and `run.log`.

### Limitation: latency on hosted runners

GitHub-hosted runners add network latency that varies between runs, runners and times of day. **Latency numbers are comparable only within one run batch** (one `latency_haiku` run), never across runs or against numbers from other machines. Token counts and accuracy do not have this problem. The technical report states this as a limitation.

## Adding your strategy

Subclass `ContextStore`, register it, and add it to a config. A strategy only decides what goes into each request; the harness does batching, caching, cost and scoring. Full guide: `docs/ADDING_A_STRATEGY.md`.

```python
from ctxfrontier.store import ContextStore
from ctxfrontier.strategies.basic import render

class FirstN(ContextStore):
    """Keep the first N units."""
    name = "firstn"

    def answer(self, question, spec):
        resp = yield self.final_request(render(self.units[: int(self.arg or 50)], "csv"), question, spec)
        return resp.text
```

Then add `FirstN` to `REGISTRY` in `ctxfrontier/strategies/__init__.py`, put `"firstn:50"` in a config's `strategies` list, and run the `tests` workflow.

## How the mock works

The mock backend answers correctly only if every piece of evidence the question needs is present in the prompt, and adds 5% seeded per-call noise. Its token counts come from the same approximate tokenizer as the planner. It is good for testing plumbing, budgets, caching, scoring and reports. It says nothing about how a model behaves, and some mock patterns are artifacts (for example, lexical compression looks better at larger sizes because the oracle is a substring check).

## Repository layout

```
ctxfrontier/          package: types, budget, cache, runner, metrics, report, cli
  backends/          mock and anthropic
  strategies/        11 ContextStore strategies
  workloads/         W1–W5 generators and scorers
configs/             main_haiku, latency_haiku, check_sonnet, smoke_mock
tests/               unit and end-to-end tests (mock only)
results/mock_pilot/  harness-check outputs from the mock
docs/                strategy guide, workloads, metrics
.github/workflows/   tests, smoke, benchmark
```

## Known gaps

- Token counts in planning use an approximate tokenizer; billed counts come from the API's usage block.
- `hier` and `lingua` are lexical stand-ins, not the published RAPTOR or LLMLingua systems.
- Workloads are synthetic and generated from fixed seeds (dev and test splits use different seeds).
- The project was renamed from TriadBench to CtxFrontier on 2026-12-14, to avoid sharing search results with a NeurIPS 2026 benchmark called TRIAD. `paper/positioning.md` has the name check.

## Licence

Apache-2.0. Workload data is generated by the code in this repository and carries the same licence.
