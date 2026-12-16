---
title: "Describe the Table, Don't Paste It, If Your Query Language Can Ask the Question: Schema Cards, Raw CSV and Output Form in CtxFrontier"
status: "Preprint draft. Findings on one workload (W1, tabular QA): real model results for H2 and H5 (Section 5); the other pre-registered hypotheses were not run."
date: 2026-12-16
licence: CC BY 4.0 (text), MIT (code)
---

# Abstract

Agents rebuild their context on every model call, and how that context is represented decides how many tokens are billed, how long the user waits and whether the answer is right. We report two pre-registered findings on tabular question answering (W1 of the CtxFrontier benchmark), with distinct questions and equal output caps across arms. **Setting:** one synthetic table family (seeded orders tables), one provider (Anthropic), Claude Haiku 5.5 without reasoning (thinking disabled, effort low) as the primary model, and Claude Sonnet 5.5 (between-tools thinking) as a 10-question check. **H2 (schema card plus a query engine vs pasted rows):** on an 800-row orders table, Haiku given a schema card and one query in a small JSON query language that the harness executes answered 30 of 30 questions correctly, against 0.40 [0.25, 0.58] when the raw CSV was pasted (paired +0.60 [+0.43, +0.77]; exact McNemar p = 7.6 × 10⁻⁶, 18 discordant pairs, all favouring the schema arm), using 1.8% of the input tokens, at $0.06 against $2.48 per 1,000 questions, and answering in 0.51 s median against 3.37 s with the same time to first token; 98% of the latency gap is decode time. Raw CSV got every lookup right and most aggregates wrong. Sonnet showed the same +0.60 gap (n = 10, p = 0.0312). The win is bounded by the query language: on 10 questions it cannot express (median, percentage, an OR condition, distance from the mean), the schema arm scored 0/10, abstaining on 8, while raw CSV got 1/10. A raw-CSV arm with the same query engine was not run, so the result compares a schema card plus an executor with pasted rows, not representations alone. **H5 (answer with IDs instead of restating rows):** prose answers took about twice as long end to end (2.13 s vs 0.93 s median, paired +1.04 s [+0.83, +1.28]) with the same time to first token, but used 3.44× the output tokens [2.80, 4.43], short of the pre-registered 5×; accuracy was inconclusive at n = 30 (McNemar p = 1.0). The pre-registered 2,000-row H2 cell was confounded by output truncation and is not reported as an effect, and the other six hypotheses were not run. Code, workflows and all raw outcomes are released at https://github.com/pavankalyan-Maturi/ctxfrontier; the runs overspent their plan, and Appendix B gives the cause and the fix.

# 1. Introduction

Context engineering, "curating and maintaining the optimal set of tokens (information) during LLM inference" (Anthropic, 2025), is now a central design choice for agents. Practitioners still ask a simple question without a standard answer: *for my kind of agent work, which representation of the same information is cheapest, fastest and still correct?*

Three facts make the question hard. Long context degrades quality unevenly (Liu et al., 2023; Hong et al., 2025; Modarressi et al., 2025). Latency is asymmetric: output tokens cost far more time than input tokens (Patel et al., 2023; Zhong et al., 2024; Microsoft Azure OpenAI latency guide). And cost depends on caching, which some techniques break by design.

This paper reports findings on one workload, tabular question answering over an orders table, from CtxFrontier, an open harness that holds the workload fixed and varies the context representation (design in Appendix A). Its contributions are:

1. **An equal-cap, distinct-question protocol** for representation studies: every arm in a cell gets the same output cap and the same distinct questions, and deviations from the pre-registered design are listed (Section 4).
2. **H2 on two models with cost and latency:** a schema card plus a harness-run query beats pasted CSV rows by 60 points at 800 rows, at about 2% of the input tokens and a fraction of the time (Section 5.1).
3. **The boundary of that win:** outside its query language the schema arm abstains rather than guesses, and scores zero (Section 5.2).
4. **What the latency saving is made of:** in both timed runs, decode time explains essentially the whole gap, and time to first token does not move with 55× fewer input tokens (Section 5.3).
5. **H5, the cost of answering in prose:** 3.44× the output tokens and about twice the latency, at no detectable accuracy gain (Section 5.4).

We do not claim a new technique. Answering table questions by having a model write a program that is executed on the table is established (Section 7); the contribution is a controlled, pre-registered measurement of what that buys against pasting the table, in tokens, dollars and seconds.

# 2. Background

**Rate–distortion with a time axis.** Context compression is a rate–distortion problem (Shannon, 1959) with tokens as rate and task error as distortion. Power–rate–distortion analysis adds a compute axis (He et al., 2005); for agents the third axis is latency. A recent survey frames KV eviction, prompt pruning and agent memory consolidation as one compaction problem and notes repeated agent compaction "is almost never measured" (Colaco & Lahjouji, 2026).

**Prefill and decode.** Time to first token is dominated by prefill, which scales with input tokens and is cut by prefix caching (SGLang RadixAttention, 2312.07104; provider prompt caching). Time after the first token is dominated by decode, which scales with output tokens. Reducing output (IDs instead of prose) and reducing input (retrieval, compression) therefore act on different parts of latency.

A longer survey with a master table of 30 technique groups is in the accompanying research report (`research/report.md`).

# 3. Setup

**Workload.** W1 is tabular question answering over an orders table generated from fixed seeds (dev 1000, test 2000), so it is reproducible byte-for-byte and absent from training data in this form. Every item has an exact gold answer; no LLM judge is used. Question types are lookup, count, sum, argmax and list IDs. W1 also varies the **output form**: `ids` (return order IDs) or `prose` (restate each row), to measure output-side cost on the same question.

**Arms.**

- **Raw CSV** (`full:csv`): the whole table pasted as CSV, question last; the model answers directly.
- **Schema card plus query engine** (`schema`): a schema card (row count, column types, numeric ranges, distinct values of low-cardinality columns, 3 sample rows); the model writes one query in a small JSON query language (filters plus `value`, `count`, `sum`, `list`, `argmax_sum`) and the harness executes it on the full table. This is a sandboxed query language, **not general code execution**, and its operators cover exactly the W1 question types. A raw-CSV arm that also has the query engine was not run (Section 8).
- **Schema card, open** (`schema:open`): as above, plus one line allowing an answer from the card or `CANNOT_ANSWER` when no single query fits. Used only for the out-of-DSL test.

**Models.** Primary: `claude-haiku-5-5` with thinking disabled and effort `low`. Check: `claude-sonnet-5-5` with `between_tools` thinking (the API rejects `disabled` on this model) and effort `low`, on 10 questions per arm. One provider only.

**Runs.** Quality runs use the Message Batches API (50% discount). Latency runs use sequential streaming calls with concurrency 1 from a GitHub-hosted runner, recording time to first token (TTFT) and end-to-end time per call. Every arm in a cell has the same 2,000-token output cap, and no answer in the reported runs was truncated. No call used prompt caching.

**Metrics.** Accuracy with Wilson 95% intervals; paired bootstrap intervals over questions (2,000 resamples) for differences; exact McNemar tests on discordant pairs; mean input and output tokens; cost per question at list price with the batch discount; TTFT and latency p50/p95; and a decomposition of latency into TTFT and decode time (total minus TTFT). The derived statistics are computed by `scripts/derived_stats.py` into `results/real/derived_stats.md`.

**Verdicts.** Thresholds were fixed before any real data. A verdict is SUPPORTED or REFUTED only when the paired interval lies wholly on one side of the threshold; otherwise INCONCLUSIVE. Hypotheses that were not run are NOT RUN.

# 4. Deviations from pre-registration

The pre-registered design is in Appendix A. The runs reported here differ from it as follows; all changes were made before the reported runs.

| hypothesis | planned | run | why changed | verdict |
|---|---|---|---|---|
| H2 (schema non-inferior to raw CSV, −5-point margin) | 400 test items at 2,000 rows, Haiku, one repeat; output caps 400 (raw CSV) and 300 (schema) in the main run | 30 distinct questions per arm at 800 rows (Haiku), 10 per arm (Sonnet), 15 per arm for latency; equal 2,000-token cap; no truncation | at 2,000 rows 75% of raw-CSV answers hit the cap and each prompt crossed the 100K price tier; the main run's generator repeated questions | SUPPORTED at 800 rows; NOT TESTED at 2,000 rows (confounded) |
| H2 out-of-DSL test | not planned | 10 questions per arm that the query language cannot express, Haiku, `schema:open` vs raw CSV | added to test the boundary of the H2 win | descriptive only (no threshold was registered) |
| H5 (IDs cut output tokens at least 5×, at most 5 points less accurate, lower latency) | 160 paired id-list items (80 at 50 rows, 80 at 200), plus 30 sequential latency pairs; main-run caps 400 (IDs) and 2,000 (prose) | 30 pairs at 200 rows in one sequential streaming run; equal 2,000-token cap | main-run caps were unequal, so its H5 numbers are withdrawn | tokens REFUTED (3.44× [2.80, 4.43], below 5×); latency SUPPORTED; accuracy INCONCLUSIVE |
| Sonnet check | 92 calls on H2, H5 and H4 | 20 calls on H2 only | budget stopped after the overrun (Appendix B) | as H2 |
| H1, H3, H4, H6, H7, H8 | planned in the main run | not run under the final design | main run had repeated questions and unequal caps; budget stopped | NOT RUN |
| Budget | about $2.80 planned, $4.00 at worst, $4.50 stop | $6.90 spent | token estimate too low for CSV (Appendix B) | n/a |

# 5. Results

All numbers below come from the files named in `results/real/TRACE.md`.

## 5.1 H2: schema card plus query engine vs raw CSV

**Clean run** (`h2_clean_haiku`, claude-haiku-5-5, 800 rows, 30 distinct questions per arm: 8 lookup, 8 count, 7 sum, 7 argmax; both arms capped at 2,000 output tokens; no answer was truncated):

| arm | accuracy [Wilson 95%] | truncated | input tokens / question | output tokens / question |
|---|---|---|---|---|
| raw CSV | 0.40 [0.25, 0.58] | 0/30 | 45,414 | 847 |
| schema card + harness-run query | 1.00 [0.89, 1.00] | 0/30 | 826 | 56 |

Paired difference (schema minus CSV): **+0.60 [+0.43, +0.77]** (bootstrap over items). Of 30 pairs, 12 were right in both arms, 18 only in the schema arm and none only in raw CSV (exact McNemar p = 7.6 × 10⁻⁶). Raw CSV got every lookup right (8/8) and 4/7 argmax, but no count (0/8) and no sum (0/7). The schema arm used 1.8% of the input tokens and 7% of the output tokens. On claude-sonnet-5-5 (10 questions per arm, same cap, no truncation) the result is the same: 0.40 [0.17, 0.69] vs 1.00 [0.72, 1.00], paired +0.60 [+0.30, +0.90] (6 discordant pairs, all favouring the schema arm; exact McNemar p = 0.0312), output 382 vs 52 tokens.

**Cost per question** (list price, Batch API discount, from `outcomes.jsonl`): on Haiku, raw CSV cost $2.48 per 1,000 questions and the schema arm $0.06; on Sonnet, $47.32 and $1.09. Per correct answer, raw CSV on Haiku cost $0.006206 against $0.000055.

**By question type** (same runs; Wilson 95% intervals):

| question type | Haiku raw CSV | Haiku schema | Sonnet raw CSV | Sonnet schema |
|---|---|---|---|---|
| lookup | 8/8, 1.00 [0.68, 1.00] | 8/8, 1.00 [0.68, 1.00] | 3/3 | 3/3 |
| count | 0/8, 0.00 [0.00, 0.32] | 8/8 | 0/3 | 3/3 |
| sum | 0/7, 0.00 [0.00, 0.35] | 7/7 | 1/2 | 2/2 |
| argmax | 4/7, 0.57 [0.25, 0.84] | 7/7 | 0/2 | 2/2 |
| count + sum + argmax | 4/22, 0.18 [0.07, 0.39] | 22/22, 1.00 [0.85, 1.00] | 1/7, 0.14 [0.03, 0.51] | 7/7, 1.00 [0.65, 1.00] |

The whole H2 gap comes from aggregate questions: on lookups both arms are perfect. Because the harness computes the aggregate exactly once the query is right, the schema arm measures whether the model can write the right query, while the raw-CSV arm measures whether it can count and add over 800 rows in its head. So H2 compares a schema card plus a query engine with pasted rows, not two representations of the same information to the same reader: the 1.00 reflects both the smaller context and an exact executor whose operators match the four question types. A raw-CSV arm with the same executor would separate the two and was not run (Section 8).

## 5.2 H2 outside the query language

**Out-of-DSL test** (`h2_outdsl_haiku`, Haiku, 800 rows, Batch API, cap 2,000, no truncation): 10 distinct questions per arm that the query language cannot express in one query (3 medians, 3 percentages, 2 two-column OR conditions, 2 "which order is furthest from the mean"). The schema arm (`schema:open`) gets the same card and query instructions plus one line: if no single query fits, answer from the card or reply `CANNOT_ANSWER`. It never sees raw rows, and a query it writes anyway is still executed and scored.

| arm | accuracy [Wilson 95%] | abstained (CANNOT_ANSWER) | forced a query | output tokens / question |
|---|---|---|---|---|
| raw CSV | 0.10 [0.02, 0.40] | 0/10 (1 reply was "UNKNOWN", scored wrong) | n/a | 1,238 |
| schema card (open) | 0.00 [0.00, 0.28] | 8/10 | 2/10, both wrong | 90 |

Paired, schema minus raw CSV: −0.10 [−0.30, 0.00]. Outside the DSL, the schema arm abstains (8/10) while raw CSV gives 9 answers, 8 of them wrong, and replies "UNKNOWN" once, which the scorer counts as a wrong answer rather than an abstention. Both forced queries were medians written as a `list` query, which returned the whole column instead of one number. Raw CSV got only one right (an outlier question); its medians, percentages and OR counts were all off. Outside its query language the schema arm mostly abstains rather than guessing, which is honest but scores zero, so the in-DSL 1.00 holds only for questions the query language can express.

**2,000 rows (the pre-registered size, from `main_haiku`) is not a clean test.** Output caps differed (400 for raw CSV, 300 for schema), 299 of 400 raw-CSV answers (75%) hit the cap and were scored wrong, and each raw-CSV prompt was about 113K tokens, above Haiku's 100K price tier. As scored, schema 1.00 vs raw CSV 0.27, but that gap is confounded by truncation and is not reported as an H2 effect. The 101 raw-CSV answers that finished scored 0.96; they skew toward short-answer questions, so that is not an unbiased estimate either.

Verdict against the pre-registered H2 (schema at most 5 points worse than raw CSV at 2,000 rows): **SUPPORTED at 800 rows** (the paired interval lies wholly above −5 points), a deviation in size; **NOT TESTED at 2,000 rows** (confounded).

## 5.3 H2 latency, and what the saving is made of

**H2 latency** (`h2_latency_haiku`, a separate sequential streaming run on Haiku: same design, 15 distinct questions per arm, cap 2,000, no truncation, from a GitHub-hosted runner):

| arm | accuracy [Wilson 95%] | TTFT p50 / p95 | total latency p50 / p95 |
|---|---|---|---|
| raw CSV | 0.33 [0.15, 0.58] | 0.44 / 0.53 s | 3.37 / 6.01 s |
| schema card + harness-run query | 1.00 [0.80, 1.00] | 0.38 / 0.52 s | 0.51 / 0.68 s |

Paired, schema minus raw CSV: total latency **−2.72 s [−3.67, −1.75]** (ratio of means 0.17×); TTFT −0.04 s [−0.08, +0.00], no clear difference despite 55× fewer input tokens; accuracy +0.67 [+0.40, +0.87], consistent with the batch run. The time saved is decode time: raw CSV wrote 822 output tokens per question against 57. Latency is comparable only within this run. No call used prompt caching: the raw-CSV arm sends no `cache_control`, and the API reported `cache_read_input_tokens` = 0 and `cache_creation_input_tokens` = 0 for all 30 calls (also for every call of the other paid runs), so the raw-CSV TTFT is an uncached prefill time and its cost is the uncached input rate.

**What the latency gap is made of** (`scripts/derived_stats.py` on `h2_latency_haiku/calls.jsonl` and `latency_haiku/calls.jsonl`; decode time = total minus TTFT, means over calls):

| run | arm | output tokens | TTFT s | decode s | total s | decode share |
|---|---|---|---|---|---|---|
| H2 latency | raw CSV | 822 | 0.445 | 2.810 | 3.255 | 86% |
| H2 latency | schema card + query | 57 | 0.403 | 0.137 | 0.539 | 25% |
| H5 | IDs | 169 | 0.458 | 0.630 | 1.087 | 58% |
| H5 | prose | 582 | 0.444 | 1.688 | 2.132 | 79% |

In H2, decode time accounts for 98% of the mean latency gap (2.674 of 2.716 s) and TTFT for the rest (0.042 s); in H5, decode accounts for all of it (TTFT moves 0.013 s the other way). A least-squares fit of total latency on output tokens gives 0.386 s plus 3.44 ms per output token for the H2 run (R² 1.00, but the 30 calls form two clusters, one per arm) and 0.567 s plus 2.78 ms per output token for H5 (R² 0.93, 60 calls). So in this setting the latency benefit of both interventions is their output-length benefit, at roughly 3 ms per output token. TTFT does not fall with 55× fewer input tokens because at 45,414 uncached input tokens, prefill on the provider side is small next to the fixed cost of a request from a hosted runner; that is a property of this provider and setup, not of prefill in general. The schema arm's latency is the model call only; the harness executes the query locally afterwards, and that time is not included.

## 5.4 H5: answering with IDs vs restating rows (equal caps only)

`latency_haiku`, claude-haiku-5-5, raw CSV at 200 rows, 30 distinct id-list questions each asked both ways, both arms capped at 2,000 output tokens, sequential streaming calls from a GitHub-hosted runner:

| arm | accuracy [Wilson 95%] | truncated | output tokens / question | TTFT p50 / p95 | total latency p50 / p95 |
|---|---|---|---|---|---|
| IDs | 0.60 [0.42, 0.75] | 0/30 | 169 | 0.43 / 0.62 s | 0.93 / 2.07 s |
| prose | 0.57 [0.39, 0.73] | 0/30 | 582 | 0.43 / 0.53 s | 2.13 / 3.20 s |

Input was 11,345 tokens per question for both arms (prose instructions add 20). Paired, prose minus IDs: accuracy −0.03 [−0.30, +0.23] (9 pairs right only with IDs, 8 only with prose; exact McNemar p = 1.0); output **+413 tokens [+340, +488], 3.44× (ratio of means; paired bootstrap interval [2.80, 4.43])**; total latency **+1.04 s [+0.83, +1.28], about 2× (ratio of means 1.96×)**; TTFT −0.01 s [−0.05, +0.02], no difference.

Verdict against the pre-registered H5 (at least 5× fewer output tokens, at most 5 points less accurate, lower latency): latency **SUPPORTED**; tokens **REFUTED** (3.44×, interval [2.80, 4.43] wholly below 5×); accuracy **INCONCLUSIVE** at n = 30. Per question, prose cost $1.43 per 1,000 questions against $1.22 for IDs. Earlier H5 numbers from `main_haiku` are withdrawn because its arms had unequal caps (400 for IDs, 2,000 for prose).

Raw outcomes, call logs and the spend ledger are in `results/real/`; per-cell tables in `results/real/cell_metrics.md`, derived statistics in `results/real/derived_stats.md`, and the source of every number in `results/real/TRACE.md`.

## 5.5 Not run, and confounded

- **Not run: H1, H3, H4, H6, H7 and H8.** None was run under the final design (distinct questions, equal output caps). The overspent main run produced data for H1 and H6 to H8 and a W4 half of H3, but its generator repeated questions and its arms had unequal caps, so those numbers are not reported. H4 has no data.
- **Confounded: H2 at 2,000 rows.** In the main run 75% of raw-CSV answers hit a 400-token cap (the schema arm had 300), so its 1.00 vs 0.27 is not an effect estimate. H2 at the pre-registered 2,000 rows under equal caps remains untested.

# 6. Limitations

- **Small samples.** The clean H2 run has 30 questions per arm on Haiku and 10 on Sonnet, the H2 latency run 15, the out-of-DSL test 10; H5 has 30 pairs. The H2 gap is large enough to separate, but per-type cells have 2 to 8 questions, and H5's accuracy comparison is inconclusive at this n.
- **Synthetic tables.** W1 uses one generated orders table with regular columns and no missing or messy values. Real tables would be harder for both arms, and especially for writing a correct query.
- **Executor, not only representation.** No arm gave raw CSV the same query engine, so the H2 gap mixes two effects: a smaller context and exact execution of aggregates. The out-of-DSL test bounds the second from one side only.
- **Query language matched to the questions.** The `schema` arm's JSON DSL has exactly the operators the four W1 question types need, and it is not general code execution. On 10 questions it cannot express (median, percentage, OR condition, distance from the mean), the schema arm scored 0/10 (8 abstentions, 2 wrong forced queries) against 1/10 for raw CSV. So its 1.00 holds only inside the query language; a general-purpose language was not tested.
- **Single provider, non-reasoning primary model.** Two Anthropic models: Haiku 5.5 with thinking disabled and effort low, and Sonnet 5.5 with between-tools thinking on 10 questions per arm. The raw-CSV arm is the one that needs in-head arithmetic, so a reasoning-enabled model may narrow the gap; the Sonnet check, which did not narrow it, is a small partial answer. Transfer to other providers or open models is untested.
- **H3 and H4 not run.** H4 has no real data. H3's W2 summary cells were never answered; only a W4 half exists in the overspent main run and is not reported. H1 and H6 to H8 have data from that run but are not reported in this draft, because its generator repeated questions and its output caps differed between arms.
- **Batch latency not measured.** The Batch API runs (clean H2 on Haiku and Sonnet) have no latency. H2 latency comes from a separate sequential Haiku run with 15 questions per arm, and there is no Sonnet latency.
- **Latency on hosted runners.** Timed runs execute on GitHub-hosted runners, which add network latency that varies between runs, runners and times of day. Latency numbers are comparable only within one run, never across runs or with other machines. Token counts and accuracy are unaffected.
- **2,000-row truncation.** In the main run the pre-registered 2,000-row H2 cell gave raw CSV a 400-token output cap and the schema arm 300; 299 of 400 raw-CSV answers (75%) hit the cap and were scored wrong, and each raw-CSV prompt was about 113K tokens. Its 1.00 vs 0.27 is not reported as an effect, and the clean test was moved to 800 rows. H2 at 2,000 rows remains untested under equal caps.
- **Budget overrun.** The runs cost $6.90 against a plan of $4.00 at worst, because the planner underestimated CSV tokens; Appendix B gives the cause and the fix.
- **Shared ledger.** The budget stop is cumulative across runs by design; a large first run reduces what later runs can spend.

Which way the main threats point: messy real tables make query writing harder (against the schema arm); reasoning effort helps in-head arithmetic (against the raw-CSV arm). The result is a finding about this setting, not a general law.

# 7. Related work

**Table QA with executors and text-to-SQL.** Having a language model write a program that is executed on the table, instead of reading every row, is established. Binder (Cheng et al., 2022, 2210.02875) maps a question to SQL or Python with embedded model calls and executes it, evaluated on WikiTableQuestions and TabFact. Program of Thoughts (Chen et al., 2022, 2211.12588) delegates computation to an external interpreter, including on the tabular TabMWP set. Chain-of-Table (Wang et al., 2024, 2401.04398) has the model generate table operations that are executed step by step. StructGPT (Jiang et al., 2023, 2305.09645) gives the model interface functions that read only the relevant parts of tables and databases. TableRAG (Chen et al., 2024, 2410.04739) retrieves from the schema and cells so the whole table need not fit in the prompt. Text-to-SQL is the most studied form: Spider (Yu et al., 2018, EMNLP; 1809.08887) and BIRD (Li et al., 2023, 2305.03111) are standard benchmarks, and DIN-SQL (Pourreza & Rafiei, 2023, 2304.11015) is a representative prompting method. Our schema arm is a deliberately small instance of this family. What we add is not the method but a controlled, pre-registered comparison against pasting the table, with equal output caps, distinct questions, and token, dollar and latency costs, plus an explicit test of what happens outside the executor's language.

**Context-management benchmarks.** Three 2026 studies are closest. *Beyond Token Savings* (Satish et al., 2609.32961) compares 65 context-compression policies (truncation, tool-result clearing, summaries and their combinations) for coding agents on SWE-bench Verified and Terminal-Bench with three open-weight models, and shows that fewer tokens can mean longer end-to-end runs; it reports wall-clock time, not time to first token, and computes no Pareto frontier. *BudgetBench* (Rao & Jaggi, 2609.13149) varies the per-call input-token budget across memory strategies (truncation, summary buffer, episodic RAG and others) on local models and states that a Pareto analysis is out of reach with its missing cells. *DolphinBench* (Rathi et al., 2609.24971) requires every submission to report accuracy, total cost and median task latency on three synthetic personas with about 500K tokens of history each, and maps one Pareto frontier across whole configurations (harness, agent model and memory system) at that fixed history length. CtxFrontier instead holds model and harness fixed and traces how the frontier moves with context size inside each workload. As far as the three papers show, none varies table representation, output form, cache layout or handoff format, and none separates time to first token from total time. Other neighbours: CTXAgent (2610.34425), AgentMemBench (2608.00009), Mem0 and LoCoMo evaluations (2504.19413; 2601.07978), Don't Break the Cache (2601.06007). Long-context evaluations: Lost in the Middle (2307.03172), NoLiMa (2502.05167), Context Rot (Chroma, 2025), multi-turn degradation (2505.06120). Retrieval vs long context: 2310.03025, 2407.16833, 2409.01666, 2410.05983. Compression: LLMLingua family (2310.05736, 2310.06839, 2403.12968), Selective Context (2310.06201), ACON (2510.00615). Memory: MemGPT (2310.08560), A-MEM (2502.12110), sleep-time compute (2504.13171). Serving: Splitwise (2311.18677), DistServe (2401.09670), PagedAttention (2309.06180), RadixAttention (2312.07104), CacheBlend (2405.16444). Output formats: Diff-XYZ (2510.12487), 2604.27296, Skeleton-of-Thought (2307.15337). CtxFrontier differs in making the representation the only variable across five structurally different workloads, and in separating prefill and decode time per strategy.

# 8. Future work

1. **A raw-CSV arm with the same query engine.** The model sees the pasted rows and may also write one query that the harness executes. This separates the representation effect from the executor effect in H2 and is the first experiment to run.
2. **H2 at 2,000 rows under equal caps,** with exact token counting so prompts stay under the 100K price tier, or an explicit test across it.
3. **A general-purpose query language** (SQL or sandboxed Python) for the schema arm, to test whether the out-of-DSL zero is a property of the small DSL.
4. **Real, messy tables** and a reasoning-enabled primary model.
5. **The remaining pre-registered hypotheses** (H1, H3, H4, H6 to H8) under the final design.

# 9. Reproducing

Code, workflows and raw results: https://github.com/pavankalyan-Maturi/ctxfrontier (see `REPRODUCE.md`).

```
# Replay every reported number from the cached responses, at $0:
#   GitHub Actions → analyze_cached
# Local, no key, no spend:
python -m pip install -e ".[dev]" && python -m pytest -q
python scripts/derived_stats.py && python scripts/trace_check.py
# Paid runs (GitHub Actions, secret BENCH_ANTHROPIC_KEY): benchmark with
#   h2_clean_haiku, h2_latency_haiku, h2_outdsl_haiku, latency_haiku, check_sonnet
```

All logs (`calls.jsonl`, `outcomes.jsonl`), the ledger and the per-cell tables for the reported runs are in `results/real/`.

# References

Identifiers are arXiv numbers unless marked. Every entry was checked at its primary source on 2026-12-14 (see `research/`); the table-QA and text-to-SQL entries were checked on 2026-12-16 at the links given.

- Anthropic (2025). Effective context engineering for AI agents. anthropic.com/engineering.
- Chen, S.-A., Miculicich, L., Eisenschlos, J. M., et al. (2024). TableRAG: Million-Token Table Understanding with Language Models. 2410.04739. https://arxiv.org/abs/2410.04739
- Chen, W., Ma, X., Wang, X., et al. (2022). Program of Thoughts Prompting: Disentangling Computation from Reasoning for Numerical Reasoning Tasks. 2211.12588. https://arxiv.org/abs/2211.12588
- Cheng, Z., Xie, T., Shi, P., et al. (2022). Binding Language Models in Symbolic Languages. 2210.02875. https://arxiv.org/abs/2210.02875
- Jiang, J., Zhou, K., Dong, Z., et al. (2023). StructGPT: A General Framework for Large Language Model to Reason over Structured Data. 2305.09645. https://arxiv.org/abs/2305.09645
- Li, J., Hui, B., Qu, G., et al. (2023). Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs. 2305.03111. https://arxiv.org/abs/2305.03111
- Pourreza, M., Rafiei, D. (2023). DIN-SQL: Decomposed In-Context Learning of Text-to-SQL with Self-Correction. 2304.11015. https://arxiv.org/abs/2304.11015
- Wang, Z., Zhang, H., Li, C.-L., et al. (2024). Chain-of-Table: Evolving Tables in the Reasoning Chain for Table Understanding. 2401.04398. https://arxiv.org/abs/2401.04398
- Yu, T., Zhang, R., Yang, K., et al. (2018). Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task. EMNLP 2018, pp. 3911–3921. https://aclanthology.org/D18-1425/ (arXiv 1809.08887)
- Anthropic (2026). Pricing, Long context pricing (Claude Haiku 5.5). https://platform.claude.com/docs/en/about-claude/pricing#long-context-pricing. Accessed 2026-12-15.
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

# Appendix A. Benchmark design

CtxFrontier holds agent workloads fixed and varies only the context representation. This appendix describes the full pre-registered design; only W1 results are reported in the main text.

## A.1 Workloads

All workloads are generated from fixed seeds (dev 1000, test 2000), so they are reproducible byte-for-byte and absent from training data in this form. Every item has an exact gold answer; no LLM judge is used.

| id | workload | size axis (sizes run) | question types | why it stresses context |
|---|---|---|---|---|
| W1 | Tabular QA over an orders table | rows (50, 200, 800, 2,000) | lookup, count, sum, argmax, list IDs | raw rows grow linearly; aggregations need every row |
| W2 | Support chat | turns (20, 60, 150) | current value of a fact that may have been updated | stale values compete with current ones |
| W3 | Multi-hop documents | documents (50, 200, 600) | 2- and 3-hop chains | lexical retrieval finds hop 1 but not later hops |
| W4 | Tool-using inventory agent | steps (10, 25, 50, 100) | current stock, warehouse or price after moves | tool results are superseded |
| W5 | Three-agent handoff | turns per agent (6, 20, 60) | a fact from stage A or B, asked at stage C | facts must survive two handoffs |

W1 also varies the **output form**: `ids` (return order IDs) or `prose` (restate each row), to measure output-side cost on the same question. W6 (coding agent, scored by tests) is designed but not built.

## A.2 Strategies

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
| `schema` | schema card (row count, column types, numeric ranges, distinct values of low-cardinality columns, 3 sample rows); the model writes one query in a small JSON DSL (filters plus `value`, `count`, `sum`, `list`, `argmax_sum`) and the harness executes it on the full table | 1 | W1 only. A sandboxed query language, **not general code execution**; its operators cover exactly the W1 question types |

## A.3 Measurement protocol

**Models.** Primary: `claude-haiku-5-5` with thinking disabled and effort `low`. Check: `claude-sonnet-5-5` with `between_tools` thinking (the API rejects `disabled` on this model) and effort `low`, planned at 92 calls (see Planned matrix).

**Quality runs** use the Message Batches API (50% discount) when a round has at least 20 requests, sync calls otherwise. Multi-call strategies run in lock-step rounds.

**Latency runs** use sequential streaming calls with concurrency 1, recording TTFT and end-to-end time per call; per-question latency sums its calls.

**Metrics.** Accuracy with Wilson 95% intervals; mean billed input, cache-read, cache-write and output tokens; calls per question; cost at list price with discounts; TTFT and latency p50/p95; W2 SLO hit rate (TTFT ≤ 1.5 s); per (workload, size) Pareto frontier over mean input tokens and accuracy; normalised frontier area over log tokens; accuracy per 1k input tokens; degradation slope (OLS of accuracy on log2 size); paired bootstrap intervals (2,000 resamples) for hypothesis contrasts.

**Budget.** Every request is counted exactly with the token-counting endpoint before it is sent and priced at its exact input plus its full output cap; prompts above 95K tokens are refused; batches go out in chunks of at most $0.25, each reserved against a cumulative ledger before submission. (The original guard, an approximate input × 1.3 estimate, failed; Appendix B.) The plan step trims the most expensive cells if the upper bound does not fit. Responses are cached on disk keyed by full request, model, settings and mode, so reruns are free and exact.

**Validity.** Separate seeds for dev and test; oracle hints that drive the mock are never sent to the API (unit-tested); refusals and failed calls are logged as their own outcome; prompts above 100K approximate tokens are dropped from the plan (72 W1 episodes at 2,000 rows in JSON, Markdown and key-value formats); the Sonnet run checks whether Haiku findings transfer.

**Planned matrix.** `main_haiku`: 3,130 episodes, 5,092 calls, estimated $2.03 (upper bound $2.87). `latency_haiku`: 325 calls, $0.27 ($0.38). `check_sonnet`: 92 calls on H2, H5 and H4, $0.50 ($0.75). Total about $2.80 (upper bound $4.00, below the $4.50 auto-stop). These are the pre-run plan figures from `ctxfrontier plan`; actual spend is in Section 4 and Appendix B. The matrix is weighted toward the two headline hypotheses (Appendix A.5); other cells use 24–30 items.

## A.4 Pre-registered hypotheses

Thresholds were fixed before any real data. A verdict is SUPPORTED or REFUTED only when the paired interval lies wholly on one side of the threshold; otherwise INCONCLUSIVE.

| id | hypothesis | test | prior evidence |
|---|---|---|---|
| H1 | CSV uses ≤ 60% of JSON's input tokens with accuracy within 5 points (W1, all sizes) | paired diff per size | format effects reported by 2305.13062, 2310.10358, 2411.10541 |
| H2 | At 2,000 rows, schema card plus harness-executed JSON query is non-inferior (−5 points) to raw CSV; report the crossover size | paired diff; crossover N | 2510.14808, 2611.32006 |
| H3 | At the longest chat, a rolling summary is within 10 points of full context at ≤ 50% of its tokens (W2); typed slots are non-inferior to full at ≤ 25% of tokens (W4) | paired diff | 2508.21433, 2505.06120 |
| H4 | A typed JSON handoff is non-inferior to a summary handoff and uses fewer tokens (W5) | paired diff | 2606.05304, 2612.04274 |
| H5 | Returning IDs instead of restating rows cuts output tokens ≥ 5× and is at most 5 points less accurate, and lowers latency | paired diff; token ratio; latency p50 | Aider edit formats; 2510.12487; 2604.27296 |
| H6 | Query-aware compression beats query-independent at the same ratio, but only the latter gets cache reads (W3) | superiority; cache-read tokens | 2310.06839 |
| H7 | On 3-hop questions, index plus fetch beats top-8 BM25 by ≥ 15 points, at extra calls | superiority | 2401.18059, 2405.14831 |
| H8 | Cache-aware layout keeps accuracy within 5 points and halves cost per question; lowers TTFT | paired diff; cost; TTFT | 2601.06007 |

## A.5 Headline hypotheses and sample sizes

We rank the hypotheses by how publishable each would be as the headline finding: H2, H5, H4, H8, H7, H3, H6, H1 (reasons in `paper/positioning.md`). H2 and H5 get most of the budget because no close 2026 benchmark measures them.

- **H2.** 400 test items at 2,000 rows (lookup, count, sum and argmax), one repeat. Target: separated 95% Wilson intervals at a 10-point accuracy gap. The items needed depend on where the rates sit (computed with the harness's `wilson()`): 137 for 0.85 against 0.95, 259 for 0.75 against 0.85, 328 for 0.65 against 0.75, 377 for 0.55 against 0.65 and 400 for 0.45 against 0.55, the hardest case. So n = 400 separates a 10-point gap at any rate, and 6–8 point gaps above 0.80. The paired bootstrap on the difference is tighter than the two separate intervals.
- **H5.** 160 paired id-list items (80 at 50 rows, 80 at 200), one repeat, plus 30 sequential latency pairs. Assuming prose uses at least 5× the output tokens, the output-token intervals separate at any plausible n. The accuracy part is a non-inferiority test with a 5-point margin; at n = 160 its interval half-width is about 0.05 when 5% of items flip in each direction, so it reads SUPPORTED only if flips are rarer than that and the mean gap is near zero; otherwise INCONCLUSIVE.

Whether the intervals actually separate depends on the real effect sizes, which are unknown until the run. The report prints both arms' intervals and states "separate" or "overlap".

The H5 accuracy margin was changed from 0 to 5 points before any real data, to match H1, H2 and H8; with a 0 margin a true tie can never read as SUPPORTED.

# Appendix B. Budget overrun

The plan allowed $4.00 at worst under a $4.50 stop; the main run cost $6.16 by itself, and total spend is $6.90, after which the budget stop was set to the ledger total so no further paid call can run. Cause: the planner estimated tokens as characters/3, but CSV tokenizes at 1.90 times that, so each 2,000-row CSV prompt was about 113K tokens, past Haiku 5.5's 100K-token tier, where input and output are both priced 5 times higher ($0.50 vs $0.10 per million input tokens; Anthropic, Pricing, accessed 2026-12-15; encoded in `ctxfrontier/pricing.py`, line 14). Those 199 calls cost $5.68, 92% of the run, and the run was sent as one batch reserved against the low estimate, so the stop could not intervene. Fix: every request is now counted exactly with the free token-counting endpoint before sending, prompts above 95K tokens are refused (`MAX_ACTUAL_TOKENS`, `ctxfrontier/runner.py` line 37), each request is priced at its exact input plus its full output cap, batches are sent in chunks of at most $0.25 (`CHUNK_USD`, same file, line 38) that are each reserved against the stop before submission, and results are written to the ledger before the cap is checked.

# Appendix C. Harness checks on the mock backend (not model results)

The mock answers correctly only when every piece of required evidence is in the prompt, with 5% seeded per-call noise. It exercises every code path. Observations below describe the harness and the mock, not any model:

- All 11 strategies run on every workload they support; 107 unit and end-to-end tests pass (15 unsupported combinations are skipped).
- A second run is served entirely from cache with zero new spend; the budget stop halts a run before the cap and marks the remaining episodes `budget_stop`.
- Output-form accounting works: on W1 the `prose` form produces about 12× the output tokens of `ids` under the mock's token counts.
- Multi-call accounting works and exposes a design property worth testing on real models: under per-call noise, a rolling summary over 150 turns compounds errors across about 15 folds, and the navigable index on 600 documents repeats the index each round, so it can cost more input tokens than full context.
- Some mock patterns are artefacts: lexical compression looks better at larger sizes because the mock's oracle is a substring check.

The mock report (`results/mock_pilot/report/`) prints every verdict as "harness check only".
