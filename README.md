# CtxFrontier

**A YCSB-style benchmark for agent context.** CtxFrontier holds the agent workload fixed and varies only how the context is represented, then measures three things together:

1. **Size**: input tokens sent (and output tokens produced),
2. **Latency**: time to first token (TTFT) and end-to-end time, reported separately,
3. **Quality**: exact-match accuracy with Wilson 95% intervals.

It reports a Pareto frontier per workload, so the answer to "which context strategy is best?" becomes "which strategies are not dominated, at what size, on which kind of work".

> **Status (2026-12-15): real results for H2 and H5 only; H1, H3, H4 and H6 to H8 are pre-registered but not run. Paid runs are stopped (spend $6.90).** Everything under `results/mock_pilot/` comes from a deterministic mock backend and tests the harness only. Real outcomes are under `results/real/`.

## Results so far (real runs)

### H2: schema card vs raw CSV

**Clean run** (`h2_clean_haiku`, claude-haiku-5-5, 800 rows, 30 distinct questions per arm: 8 lookup, 8 count, 7 sum, 7 argmax; both arms capped at 2,000 output tokens; no answer was truncated):

| arm | accuracy [Wilson 95%] | truncated | input tokens / question | output tokens / question |
|---|---|---|---|---|
| raw CSV | 0.40 [0.25, 0.58] | 0/30 | 45,414 | 847 |
| schema card + harness-run query | 1.00 [0.89, 1.00] | 0/30 | 826 | 56 |

Paired difference (schema minus CSV): **+0.60 [+0.43, +0.77]** (bootstrap over items). By question type, raw CSV got 8/8 lookups, 0/8 counts, 0/7 sums and 4/7 argmax; the schema arm got all of them. The gap is entirely on aggregate questions (raw CSV 4/22, 0.18 [0.07, 0.39], vs 22/22). The schema arm's query language has exactly the operators these four question types need, so its 1.00 is an upper bound. The schema arm used 1.8% of the input tokens and 7% of the output tokens. On claude-sonnet-5-5 (10 questions per arm, same cap, no truncation) the result is the same: 0.40 [0.17, 0.69] vs 1.00 [0.72, 1.00], paired +0.60 [+0.30, +0.90], output 382 vs 52 tokens.

**H2 latency** (`h2_latency_haiku`, a separate sequential streaming run on Haiku: same design, 15 distinct questions per arm, cap 2,000, no truncation, from a GitHub-hosted runner):

| arm | accuracy [Wilson 95%] | TTFT p50 / p95 | total latency p50 / p95 |
|---|---|---|---|
| raw CSV | 0.33 [0.15, 0.58] | 0.44 / 0.53 s | 3.37 / 6.01 s |
| schema card + harness-run query | 1.00 [0.80, 1.00] | 0.38 / 0.52 s | 0.51 / 0.68 s |

Paired, schema minus raw CSV: total latency **−2.72 s [−3.67, −1.75]** (about 0.17× the time); TTFT −0.04 s [−0.08, +0.00], no clear difference despite 55× fewer input tokens; accuracy +0.67 [+0.40, +0.87], consistent with the batch run. The time saved is decode time: raw CSV wrote 822 output tokens per question against 57. Latency is comparable only within this run. No call used prompt caching: the raw-CSV arm sends no `cache_control`, and the API reported `cache_read_input_tokens` = 0 and `cache_creation_input_tokens` = 0 for all 30 calls (also for every call of the other paid runs), so the raw-CSV TTFT is an uncached prefill time and its cost is the uncached input rate.

**Out-of-DSL test** (`h2_outdsl_haiku`, Haiku, 800 rows, Batch API, cap 2,000, no truncation): 10 distinct questions per arm that the query language cannot express in one query (3 medians, 3 percentages, 2 two-column OR conditions, 2 "which order is furthest from the mean"). The schema arm (`schema:open`) gets the same card and query instructions plus one line: if no single query fits, answer from the card or reply `CANNOT_ANSWER`. It never sees raw rows, and a query it writes anyway is still executed and scored.

| arm | accuracy [Wilson 95%] | abstained (CANNOT_ANSWER) | forced a query | output tokens / question |
|---|---|---|---|---|
| raw CSV | 0.10 [0.02, 0.40] | 0/10 | n/a | 1,238 |
| schema card (open) | 0.00 [0.00, 0.28] | 8/10 | 2/10, both wrong | 90 |

Paired, schema minus raw CSV: −0.10 [−0.30, 0.00]. Both forced queries were medians written as a `list` query, which returned the whole column instead of one number. Raw CSV answered every question but got only one right (an outlier question); its medians, percentages and OR counts were all off. Outside its query language the schema arm mostly abstains rather than guessing, which is honest but scores zero, so the in-DSL 1.00 holds only for questions the query language can express.

**2,000 rows (the pre-registered size, from `main_haiku`) is not a clean test.** Output caps differed (400 for raw CSV, 300 for schema), 299 of 400 raw-CSV answers (75%) hit the cap and were scored wrong, and each raw-CSV prompt was about 113K tokens, above Haiku's 100K price tier. As scored, schema 1.00 vs raw CSV 0.27, but that gap is confounded by truncation and is not reported as an H2 effect. The 101 raw-CSV answers that finished scored 0.96; they skew toward short-answer questions, so that is not an unbiased estimate either.

Verdict against the pre-registered H2 (schema at most 5 points worse than raw CSV at 2,000 rows): **supported at 800 rows** (schema is better and the intervals separate); **not cleanly tested at 2,000 rows**.

### H5: answering with IDs vs restating rows (equal caps only)

`latency_haiku`, claude-haiku-5-5, raw CSV at 200 rows, 30 distinct id-list questions each asked both ways, both arms capped at 2,000 output tokens, sequential streaming calls from a GitHub-hosted runner:

| arm | accuracy [Wilson 95%] | truncated | output tokens / question | TTFT p50 / p95 | total latency p50 / p95 |
|---|---|---|---|---|---|
| IDs | 0.60 [0.42, 0.75] | 0/30 | 169 | 0.43 / 0.62 s | 0.93 / 2.07 s |
| prose | 0.57 [0.39, 0.73] | 0/30 | 582 | 0.43 / 0.53 s | 2.13 / 3.20 s |

Input was 11,345 tokens per question for both arms (prose instructions add 20). Paired, prose minus IDs: accuracy −0.03 [−0.30, +0.23]; output **+413 tokens [+340, +488], 3.4×**; total latency **+1.04 s [+0.83, +1.28], about 2×**; TTFT −0.01 s [−0.05, +0.02], no difference.

Verdict against the pre-registered H5 (at least 5× fewer output tokens, at most 5 points less accurate, lower latency): the latency part holds; the token reduction is 3.4×, short of the 5× threshold; accuracy is inconclusive at n = 30. Earlier H5 numbers from `main_haiku` are withdrawn because its arms had unequal caps (400 for IDs, 2,000 for prose).

Raw outcomes, call logs and the spend ledger are in `results/real/`; per-cell tables in `results/real/cell_metrics.md`.

## Leaderboard (measured cells only)

Every row is a real run with distinct questions and equal output caps (2,000 tokens) across arms. Per-cell details for all rows: [`results/real/cell_metrics.md`](results/real/cell_metrics.md).

| cell | model | arms | accuracy [Wilson 95%] | paired difference | tokens and latency | data |
|---|---|---|---|---|---|---|
| H2, W1 @800 rows, in-DSL questions, n = 30 per arm | Haiku 5.5 | schema card vs raw CSV | 1.00 [0.89, 1.00] vs 0.40 [0.25, 0.58] | +0.60 [+0.43, +0.77] | input 826 vs 45,414; output 56 vs 847 per question | [`h2_clean_haiku/`](results/real/h2_clean_haiku/) |
| H2, W1 @800 rows, in-DSL questions, n = 10 per arm | Sonnet 5.5 | schema card vs raw CSV | 1.00 [0.72, 1.00] vs 0.40 [0.17, 0.69] | +0.60 [+0.30, +0.90] | output 52 vs 382 per question | [`check_sonnet/`](results/real/check_sonnet/) |
| H2 latency, W1 @800 rows, sequential, n = 15 per arm | Haiku 5.5 | schema card vs raw CSV | 1.00 [0.80, 1.00] vs 0.33 [0.15, 0.58] | latency −2.72 s [−3.67, −1.75] | total p50 0.51 vs 3.37 s; TTFT p50 0.38 vs 0.44 s; no prompt caching | [`h2_latency_haiku/`](results/real/h2_latency_haiku/) |
| H2, W1 @800 rows, out-of-DSL questions, n = 10 per arm | Haiku 5.5 | schema card (open) vs raw CSV | 0.00 [0.00, 0.28] vs 0.10 [0.02, 0.40] | −0.10 [−0.30, 0.00] | schema abstained 8/10 and forced 2 wrong queries; raw CSV answered all, 9 wrong | [`h2_outdsl_haiku/`](results/real/h2_outdsl_haiku/), [`reply_kinds.md`](results/real/h2_outdsl_haiku/reply_kinds.md) |
| H5, W1 @200 rows, id-list questions, n = 30 pairs | Haiku 5.5 | IDs vs prose | 0.60 [0.42, 0.75] vs 0.57 [0.39, 0.73] | prose minus IDs −0.03 [−0.30, +0.23]; latency +1.04 s [+0.83, +1.28] | output 169 vs 582 (3.4×); total p50 0.93 vs 2.13 s; same TTFT | [`latency_haiku/`](results/real/latency_haiku/) |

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
| `schema` | schema card plus one query in a small JSON DSL that the harness executes (W1; not general code execution) | query planner |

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

Code: MIT (see `LICENSE`). Workload data is synthetic, generated by the code in this repository, and is MIT like the code. Run outputs under `results/` (outcomes, call logs, ledgers) and the paper and docs text are CC BY 4.0. No third-party dataset is included. How to cite: `CITATION.cff`.
