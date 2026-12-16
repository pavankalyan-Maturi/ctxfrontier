# Reproducing CtxFrontier

Paid runs are stopped: the spend ledger is at $6.90 and the `benchmark` workflow accepts no budget above that total, so no new paid call can start. Everything below costs $0.

## 1. Check the reported numbers (local, no key)

```bash
python -m pip install -e ".[dev]"
python scripts/derived_stats.py results/real   # McNemar tests, latency decomposition, cost per question
python scripts/trace_check.py                  # every number in README, paper and launch post must be in results/real/ or TRACE.md
```

`derived_stats.py` uses the standard library only and rewrites `results/real/derived_stats.md` from `outcomes.jsonl`, `calls.jsonl` and the ledger. `results/real/TRACE.md` maps each reported number to the file it comes from.

## 2. Run the tests (local, mock backend)

```bash
python -m pytest -q
python -m ctxfrontier run configs/smoke_mock.toml --backend mock --out results/smoke
python -m ctxfrontier report results/smoke/* --out results/smoke/report
```

The `tests` workflow runs the same tests and the trace check on every push.

## 3. Replay the real runs from cached responses (GitHub Actions, $0)

Actions tab → `analyze cached results (free, no API calls)` → Run workflow. Inputs:

- `cache_key`: the Actions cache key that holds the saved responses and ledger.
- `config`: `h2_clean_haiku`, `h2_latency_haiku`, `h2_outdsl_haiku`, `latency_haiku`, `check_sonnet` or `main_haiku`.

It uses no secrets. It replays the config with `--backend replay`, which serves only cached responses; a request that is not in the cache is marked not run and is never sent. It also writes a token audit (estimated vs actual) and the report and hypothesis table, printed to the log.

## 4. Other workflows

| workflow | what it does | spends money |
|---|---|---|
| `plan_exact` | prices the remaining work of a config with the free `count_tokens` endpoint; generation is disabled | no |
| `resume_batches` | collects batches that a `benchmark` run already submitted; never submits a new one | only batches already submitted |
| `registry_maintenance` | marks a batch as settled when its cost is already in the ledger | no |
| `smoke`, `benchmark` | real API calls with the `BENCH_ANTHROPIC_KEY` secret | yes (blocked at the current ledger total) |

## 5. New paid runs

Anyone running their own copy needs their own `BENCH_ANTHROPIC_KEY` secret, a fresh ledger and a budget input to match (the workflow's upper limit is set in `.github/workflows/benchmark.yml`). The first run to do is the one the paper lists first under future work: a raw-CSV arm with the same query engine.
