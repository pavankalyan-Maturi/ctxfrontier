---
title: "CtxFrontier: Measuring Size, Latency and Quality of Agent Context Representations"
status: "Preprint draft. All model results are PENDING; the numbers in Section 7 come from a mock backend and test the harness only."
date: 2026-12-14
licence: CC BY 4.0 (text), Apache-2.0 (code)
---

# Abstract

Agents rebuild their context on every model call, and the way that context is represented decides three things at once: how many tokens are billed and held in memory, how long the user waits, and whether the answer is correct. Existing evaluations usually fix the representation and vary the model, or vary one technique on one workload. We present **CtxFrontier**, an open benchmark in the spirit of YCSB that holds five agent workloads fixed (tabular QA, multi-turn support chat, multi-hop documents, a tool-using agent and a three-agent handoff) and varies only the context representation through a common `ContextStore` interface. Eleven strategies are included, from raw context in four table formats to schema cards with harness-executed queries, BM25 retrieval, a navigable index, rolling summaries, typed state slots, lexical compression and cache-aware layout. For each workload and size we report accuracy with Wilson intervals, billed input and output tokens, calls per question, cost, time to first token and end-to-end latency, and the Pareto frontier over tokens and accuracy. We pre-register eight falsifiable hypotheses with thresholds. The harness, a budget-capped runner (total planned spend about $2.80 at list prices, $4.00 at worst, hard stop at $4.50) and GitHub Actions workflows are released. **Model results are pending the first real run and are not reported in this draft.**

# 1. Introduction

Context engineering, "curating and maintaining the optimal set of tokens (information) during LLM inference" (Anthropic, 2025), is now a central design choice for agents. The literature offers many techniques (compression, retrieval, memory systems, caching, KV eviction), but practitioners still ask a simple question without a standard answer: *for my kind of agent work, which representation of the same information is cheapest, fastest and still correct?*

Three facts make the question hard. Long context degrades quality unevenly (Liu et al., 2023; Hong et al., 2025; Modarressi et al., 2025). Latency is asymmetric: output tokens cost far more time than input tokens (Patel et al., 2023; Zhong et al., 2024; Microsoft Azure OpenAI latency guide). And cost depends on caching, which some techniques break by design (query-aware compression changes the prefix for every question).

CtxFrontier makes the representation the independent variable. Its contributions are:

1. **A workload suite** of five synthetic, seeded agent workloads with exact gold answers and a size axis each (Section 3).
2. **A strategy interface** where strategies yield requests and never call the API, so batching, caching, pricing, timing and logging are identical across strategies (Section 4).
3. **A measurement protocol** that separates quality runs (Batch API) from latency runs (sequential streaming), reports per-workload Pareto frontiers and a normalised frontier area, and ships a hard budget stop (Section 5).
4. **Eight pre-registered hypotheses** with thresholds and verdict rules (Section 6).

We do not claim the interface is new: BudgetBench (2609.13149) already defines a swappable strategy contract. What is new is the spread of workloads and the representation-first framing (Section 9).

# 2. Background

**Rate–distortion with a time axis.** Context compression is a rate–distortion problem (Shannon, 1959) with tokens as rate and task error as distortion. Power–rate–distortion analysis adds a compute axis (He et al., 2005); for agents the third axis is latency. A recent survey frames KV eviction, prompt pruning and agent memory consolidation as one compaction problem and notes repeated agent compaction "is almost never measured" (Colaco & Lahjouji, 2026). CtxFrontier measures it directly (rolling summaries over 10–150 folds).

**Prefill and decode.** Time to first token is dominated by prefill, which scales with input tokens and is cut by prefix caching (SGLang RadixAttention, 2312.07104; provider prompt caching). Time after the first token is dominated by decode, which scales with output tokens. Reducing output (IDs instead of prose) and reducing input (retrieval, compression) therefore act on different parts of latency.

A longer survey with a master table of 30 technique groups is in the accompanying research report (`research/report.md`).

# 3. Workloads

All workloads are generated from fixed seeds (dev 1000, test 2000), so they are reproducible byte-for-byte and absent from training data in this form. Every item has an exact gold answer; no LLM judge is used.

| id | workload | size axis (sizes run) | question types | why it stresses context |
|---|---|---|---|---|
| W1 | Tabular QA over an orders table | rows (50, 200, 800, 2,000) | lookup, count, sum, argmax, list IDs | raw rows grow linearly; aggregations need every row |
| W2 | Support chat | turns (20, 60, 150) | current value of a fact that may have been updated | stale values compete with current ones |
| W3 | Multi-hop documents | documents (50, 200, 600) | 2- and 3-hop chains | lexical retrieval finds hop 1 but not later hops |
| W4 | Tool-using inventory agent | steps (10, 25, 50, 100) | current stock, warehouse or price after moves | tool results are superseded |
| W5 | Three-agent handoff | turns per agent (6, 20, 60) | a fact from stage A or B, asked at stage C | facts must survive two handoffs |

W1 also varies the **output form**: `ids` (return order IDs) or `prose` (restate each row), to measure output-side cost on the same question. W6 (coding agent, scored by tests) is designed but not built.

# 4. Strategies

A strategy implements `insert`, optional `evict` / `compress`, `answer` and (for W5) `handoff`. Each method is a generator that yields `Request` objects and receives `Response` objects. All intermediate calls are counted.

| strategy | representation | calls per question | notes |
|---|---|---|---|
| `full:{csv,json,md,kv}` | all units; tables in one of four formats | 1 | baseline; format study |
| `window:N` | most recent N tokens | 1 | recency only |
| `cache` | full context in a cached system prefix, question last | 1 | prefix-cache layout |
| `rag:k` | top-k BM25 units in original order | 1 | lexical retrieval |
| `hier` | two-level BM25 over extractive block summaries and leaves | 1 | lexical stand-in for RAPTOR, not a reproduction |
| `toc` | model reads an index, fetches units by id, then answers | 2–4 | navigable index |
| `lingua:r` / `lingua_qi:r` | keep ratio r of tokens by query-aware / query-independent lexical scores | 1 | lexical stand-in for LLMLingua; only `_qi` is cacheable |
| `summary:k` | rolling model-written summary every k units plus recent units | 1 + folds | log compaction |
| `typed` | typed key/value slots, newest wins, plus last 6 raw units | 1 | W4, W5 only |
| `schema` | schema card; model writes a query in a small JSON DSL, the harness executes it | 2 | W1 only; "schema plus code" |

# 5. Measurement protocol

**Models.** Primary: `claude-haiku-5-5` with thinking disabled and effort `low`. Check: `claude-sonnet-5-5` with `between_tools` thinking (the API rejects `disabled` on this model) and effort `low`, on a subset of about 120 calls.

**Quality runs** use the Message Batches API (50% discount) when a round has at least 20 requests, sync calls otherwise. Multi-call strategies run in lock-step rounds.

**Latency runs** use sequential streaming calls with concurrency 1, recording TTFT and end-to-end time per call; per-question latency sums its calls.

**Metrics.** Accuracy with Wilson 95% intervals; mean billed input, cache-read, cache-write and output tokens; calls per question; cost at list price with discounts; TTFT and latency p50/p95; W2 SLO hit rate (TTFT ≤ 1.5 s); per (workload, size) Pareto frontier over mean input tokens and accuracy; normalised frontier area over log tokens; accuracy per 1k input tokens; degradation slope (OLS of accuracy on log2 size); paired bootstrap intervals (2,000 resamples) for hypothesis contrasts.

**Budget.** Before every call the runner reserves a pessimistic upper bound (approximate input × 1.3 plus full `max_tokens`) against a cumulative ledger and refuses calls that could cross the stop. The plan step trims the most expensive cells if the upper bound does not fit. Responses are cached on disk keyed by full request, model, settings and mode, so reruns are free and exact.

**Validity.** Separate seeds for dev and test; oracle hints that drive the mock are never sent to the API (unit-tested); refusals and failed calls are logged as their own outcome; prompts above 100K approximate tokens are dropped from the plan (72 W1 episodes at 2,000 rows in JSON, Markdown and key-value formats); the Sonnet run checks whether Haiku findings transfer.

**Planned matrix.** `main_haiku`: 3,130 episodes, 5,092 calls, estimated $2.03 (upper bound $2.87). `latency_haiku`: 325 calls, $0.27 ($0.38). `check_sonnet`: 92 calls on H2, H5 and H4, $0.50 ($0.75). Total about $2.80 (upper bound $4.00, below the $4.50 auto-stop), under the $4.50 stop. The matrix is weighted toward the two headline hypotheses (Section 6.1); other cells use 24–30 items.

# 6. Hypotheses

Thresholds were fixed before any real data. A verdict is SUPPORTED or REFUTED only when the paired interval lies wholly on one side of the threshold; otherwise INCONCLUSIVE.

| id | hypothesis | test | prior evidence |
|---|---|---|---|
| H1 | CSV uses ≤ 60% of JSON's input tokens with accuracy within 5 points (W1, all sizes) | paired diff per size | format effects reported by 2305.13062, 2310.10358, 2411.10541 |
| H2 | At 2,000 rows, schema plus harness-executed query is non-inferior (−5 points) to raw CSV; report the crossover size | paired diff; crossover N | 2510.14808, 2611.32006 |
| H3 | At the longest chat, a rolling summary is within 10 points of full context at ≤ 50% of its tokens (W2); typed slots are non-inferior to full at ≤ 25% of tokens (W4) | paired diff | 2508.21433, 2505.06120 |
| H4 | A typed JSON handoff is non-inferior to a summary handoff and uses fewer tokens (W5) | paired diff | 2606.05304, 2612.04274 |
| H5 | Returning IDs instead of restating rows cuts output tokens ≥ 5× and is at most 5 points less accurate, and lowers latency | paired diff; token ratio; latency p50 | Aider edit formats; 2510.12487; 2604.27296 |
| H6 | Query-aware compression beats query-independent at the same ratio, but only the latter gets cache reads (W3) | superiority; cache-read tokens | 2310.06839 |
| H7 | On 3-hop questions, index plus fetch beats top-8 BM25 by ≥ 15 points, at extra calls | superiority | 2401.18059, 2405.14831 |
| H8 | Cache-aware layout keeps accuracy within 5 points and halves cost per question; lowers TTFT | paired diff; cost; TTFT | 2601.06007 |

## 6.1 Headline hypotheses and sample sizes

We rank the hypotheses by how publishable each would be as the headline finding: H2, H5, H4, H8, H7, H3, H6, H1 (reasons in `paper/positioning.md`). H2 and H5 get most of the budget because no close 2026 benchmark measures them.

- **H2.** 400 test items at 2,000 rows (lookup, count, sum and argmax), one repeat. Target: separated 95% Wilson intervals at a 10-point accuracy gap. The items needed depend on where the rates sit (computed with the harness's `wilson()`): 137 for 0.85 against 0.95, 259 for 0.75 against 0.85, 328 for 0.65 against 0.75, 377 for 0.55 against 0.65 and 400 for 0.45 against 0.55, the hardest case. So n = 400 separates a 10-point gap at any rate, and 6–8 point gaps above 0.80. The paired bootstrap on the difference is tighter than the two separate intervals.
- **H5.** 160 paired id-list items (80 at 50 rows, 80 at 200), one repeat, plus 30 sequential latency pairs. Assuming prose uses at least 5× the output tokens, the output-token intervals separate at any plausible n. The accuracy part is a non-inferiority test with a 5-point margin; at n = 160 its interval half-width is about 0.05 when 5% of items flip in each direction, so it reads SUPPORTED only if flips are rarer than that and the mean gap is near zero; otherwise INCONCLUSIVE.

Whether the intervals actually separate depends on the real effect sizes, which are unknown until the run. The report prints both arms' intervals and states "separate" or "overlap".

The H5 accuracy margin was changed from 0 to 5 points before any real data, to match H1, H2 and H8; with a 0 margin a true tie can never read as SUPPORTED.

# 7. Results

**PENDING.** No model has been run. Tables, frontiers, leaderboard and verdicts will be generated by `ctxfrontier report` from the logs of the first GitHub Actions run and inserted here unchanged.

## 7.1 Harness checks on the mock backend (not model results)

The mock answers correctly only when every piece of required evidence is in the prompt, with 5% seeded per-call noise. It exercises every code path. Observations below describe the harness and the mock, not any model:

- All 11 strategies run on every workload they support; 73 unit and end-to-end tests pass (15 unsupported combinations are skipped).
- A second run is served entirely from cache with zero new spend; the budget stop halts a run before the cap and marks the remaining episodes `budget_stop`.
- Output-form accounting works: on W1 the `prose` form produces about 12× the output tokens of `ids` under the mock's token counts.
- Multi-call accounting works and exposes a design property worth testing on real models: under per-call noise, a rolling summary over 150 turns compounds errors across about 15 folds, and the navigable index on 600 documents repeats the index each round, so it can cost more input tokens than full context.
- Some mock patterns are artefacts: lexical compression looks better at larger sizes because the mock's oracle is a substring check.

The mock report (`results/mock_pilot/report/`) prints every verdict as "harness check only".

# 8. Limitations

- **Latency on hosted runners.** Real runs execute on GitHub-hosted runners, which add network latency that varies between runs, runners and times of day. **Latency numbers are comparable only within one run batch**, never across runs or with other machines. Token counts and accuracy are unaffected.
- **Synthetic workloads.** They isolate the representation variable but are cleaner than production traces.
- **Stand-ins.** `hier` and `lingua` are lexical, deterministic stand-ins for RAPTOR and LLMLingua; results say nothing about the published systems.
- **Approximate tokenizer** in planning; billed tokens come from the API usage block.
- **Two models from one provider** and a small check run on the second; transfer to other models is untested.
- **Sample size.** H2 and H5 are sized for separated intervals at the assumed effects (Section 6.1); other cells have 24–30 items (10–12 in latency and check runs), so many of their verdicts may be INCONCLUSIVE, and those will be reported as such.
- **Shared ledger.** The budget stop is cumulative across runs by design; a large first run reduces what later runs can spend.

# 9. Related work

Three 2026 studies are closest. *Beyond Token Savings* (Satish et al., 2609.32961) compares 65 context-compression policies (truncation, tool-result clearing, summaries and their combinations) for coding agents on SWE-bench Verified and Terminal-Bench with three open-weight models, and shows that fewer tokens can mean longer end-to-end runs; it reports wall-clock time, not time to first token, and computes no Pareto frontier. *BudgetBench* (Rao & Jaggi, 2609.13149) varies the per-call input-token budget across memory strategies (truncation, summary buffer, episodic RAG and others) on local models and states that a Pareto analysis is out of reach with its missing cells. *DolphinBench* (Rathi et al., 2609.24971) requires every submission to report accuracy, total cost and median task latency on three synthetic personas with about 500K tokens of history each, and maps one Pareto frontier across whole configurations (harness, agent model and memory system) at that fixed history length. CtxFrontier instead holds model and harness fixed and traces how the frontier moves with context size inside each workload. As far as the three papers show, none varies table representation, output form, cache layout or handoff format, and none separates time to first token from total time. Other neighbours: CTXAgent (2610.34425), AgentMemBench (2608.00009), Mem0 and LoCoMo evaluations (2504.19413; 2601.07978), Don't Break the Cache (2601.06007). Long-context evaluations: Lost in the Middle (2307.03172), NoLiMa (2502.05167), Context Rot (Chroma, 2025), multi-turn degradation (2505.06120). Retrieval vs long context: 2310.03025, 2407.16833, 2409.01666, 2410.05983. Compression: LLMLingua family (2310.05736, 2310.06839, 2403.12968), Selective Context (2310.06201), ACON (2510.00615). Memory: MemGPT (2310.08560), A-MEM (2502.12110), sleep-time compute (2504.13171). Serving: Splitwise (2311.18677), DistServe (2401.09670), PagedAttention (2309.06180), RadixAttention (2312.07104), CacheBlend (2405.16444). Output formats: Diff-XYZ (2510.12487), 2604.27296, Skeleton-of-Thought (2307.15337). CtxFrontier differs in making the representation the only variable across five structurally different workloads, and in separating prefill and decode time per strategy.

# 10. Reproducing

```
# GitHub Actions: add secret BENCH_ANTHROPIC_KEY, then run
#   smoke → benchmark(main_haiku) → benchmark(latency_haiku) → benchmark(check_sonnet)
# Local, mock only:
python -m pip install -e ".[dev]" && python -m pytest -q
```

All logs (`calls.jsonl`, `outcomes.jsonl`), the cache and the report are uploaded as workflow artifacts.

# References

Identifiers are arXiv numbers unless marked. Every entry was checked at its primary source on 2026-12-14 (see `research/`).

- Anthropic (2025). Effective context engineering for AI agents. anthropic.com/engineering.
- Rao, A. K. G., Jaggi, A. (2026). BudgetBench: A Budget-Tiered Protocol and Pilot Harness for Memory Strategy Evaluation in Local LLM Agents. 2609.13149.
- Rathi, S., Yadav, D., Singh, T. (2026). DolphinBench: Mapping the Pareto Frontier of Agent Memory. 2609.24971.
- Satish, R., Sinha, P., Kawada, A., Yadwadkar, N. J. (2026). Beyond Token Savings: A Systematic Study of Context Compression in LLM Agents. 2609.32961.
- Colaco, A. G., Lahjouji, N. (2026). What to Keep, What to Forget: A Rate–Distortion View of Memory Compaction. 2607.08032.
- Delétang, G. et al. (2023). Language Modeling Is Compression. 2309.10668.
- He, Z. et al. (2005). Power-Rate-Distortion Analysis for Wireless Video Communication Under Energy Constraints. IEEE TCSVT.
- Hong, K., Troynikov, A., Huber, J. (2025). Context Rot. Chroma technical report.
- Laban, P. et al. (2025). LLMs Get Lost In Multi-Turn Conversation. 2505.06120.
- Liu, N. F. et al. (2023). Lost in the Middle. 2307.03172.
- Microsoft. Performance and latency (Azure OpenAI how-to). learn.microsoft.com.
- Modarressi, A. et al. (2025). NoLiMa. 2502.05167.
- Patel, P. et al. (2023). Splitwise. 2311.18677.
- Shannon, C. E. (1959). Coding theorems for a discrete source with a fidelity criterion.
- Zhong, Y. et al. (2024). DistServe. 2401.09670.
- Plus every arXiv identifier cited inline above; full bibliographic rows are in `research/techniques_A.md`, `research/techniques_B_theory.md` and `research/prior_art_matrix.md`.
