# CtxFrontier results

> **MOCK BACKEND: these numbers test the harness only. They are NOT measurements of any model.**
> Real results are pending the GitHub Actions run (see README).

## Runs

- `main_haiku`: model `claude-haiku-5-5`, backend `mock`, mode `quality`, 3130 episodes, cumulative spend on this ledger (simulated if mock) $0.9961
- `latency_haiku`: model `claude-haiku-5-5`, backend `mock`, mode `latency`, 150 episodes, cumulative spend on this ledger (simulated if mock) $1.1648
- `check_sonnet`: model `claude-sonnet-5-5`, backend `mock`, mode `quality`, 52 episodes, cumulative spend on this ledger (simulated if mock) $1.1827

## Hypotheses

| id | model | hypothesis | measured | verdict |
|---|---|---|---|---|
| H1 | claude-haiku-5-5 | Table format at equal rows: CSV uses <=60% of JSON's input tokens and is at most 5 points less accurate. | 50 rows: acc +0.04 [+0.00, +0.12], tokens x0.42; 200 rows: acc +0.00 [+0.00, +0.00], tokens x0.40; 800 rows: acc +0.00 [+0.00, +0.00], tokens x0.40 | harness check only (mock would read SUPPORTED) |
| H2 | claude-haiku-5-5 | Schema card + code vs raw rows: At the largest table, schema card + harness-executed query is at most 5 points less accurate than raw CSV; report the row count N where it first matches raw CSV. | 50 rows: acc +0.00 [+0.00, +0.00], tokens x0.39; 200 rows: acc +0.00 [+0.00, +0.00], tokens x0.10; 800 rows: acc -0.04 [-0.12, +0.00], tokens x0.02; 2000 rows: acc +0.03 [-0.00, +0.06], tokens x0.01; arms 0.96 [0.94, 0.98] vs 0.94 [0.91, 0.96], n=400 items, CIs overlap; crossover N = 50 | harness check only (mock would read SUPPORTED) |
| H3 | claude-haiku-5-5 | Multi-turn decay and state: At the longest chat, a rolling summary stays within 10 points of full context at <=50% of its tokens (W2); typed state slots are no less accurate than full context on superseded values at <=25% of its tokens (W4). | w2_support @150: summary - full acc -0.25 [-0.46, -0.04], tokens x1.60; w4_agent @100: typed - full acc +0.04 [-0.08, +0.21], tokens x0.11 | harness check only (mock would read INCONCLUSIVE) |
| H4 | claude-haiku-5-5 | Structured handoffs: A typed JSON handoff is no less accurate than an LLM-summary handoff and uses fewer tokens. | @60: typed - summary acc +0.37 [+0.20, +0.53], tokens 241 vs 3837 | harness check only (mock would read SUPPORTED) |
| H5 | claude-haiku-5-5 | Output-side IDs: Answering with IDs instead of restating rows cuts output tokens >=5x and is at most 5 points less accurate (and lower end-to-end latency in the latency run). | ids - prose acc +0.01 [-0.04, +0.05] (n=160 items); output tokens/item 20 [19, 22] vs 251 [233, 269], CIs separate; prose uses x12.3 output tokens; p50 latency s 0.55 [0.53, 0.60] vs 2.41 [1.89, 2.77], CIs separate | harness check only (mock would read SUPPORTED) |
| H6 | claude-haiku-5-5 | Query-aware vs query-independent compression: Query-aware pruning is more accurate than query-independent pruning at the same ratio; only the query-independent context can be prompt-cached. | @600: query-aware - query-independent acc +0.29 [+0.08, +0.50]; QI cache-read tokens/item 6111 | harness check only (mock would read SUPPORTED) |
| H7 | claude-haiku-5-5 | Navigable index vs top-k retrieval: On 3-hop questions, index + fetch beats top-8 BM25 retrieval by >=15 points, at the price of extra calls. | 3-hop @600: toc - rag:8 acc +0.58 [+0.33, +0.83]; toc uses 3.2 calls/question | harness check only (mock would read SUPPORTED) |
| H8 | claude-haiku-5-5 | Cache-aware layout: Putting the shared context in a cached prefix keeps accuracy (within 5 points) and halves cost per question on repeated questions over one corpus (and lowers TTFT in the latency run). | @600: cache - full acc +0.00 [+0.00, +0.00]; cost/q $0.00016 vs $0.00108; p50 TTFT 0.36s vs 0.75s | harness check only (mock would read SUPPORTED) |
| H1 | claude-sonnet-5-5 | Table format at equal rows: CSV uses <=60% of JSON's input tokens and is at most 5 points less accurate. | no data | harness check only (mock would read NO DATA) |
| H2 | claude-sonnet-5-5 | Schema card + code vs raw rows: At the largest table, schema card + harness-executed query is at most 5 points less accurate than raw CSV; report the row count N where it first matches raw CSV. | 800 rows: acc +0.10 [+0.00, +0.30], tokens x0.02; arms 1.00 [0.72, 1.00] vs 0.90 [0.60, 0.98], n=10 items, CIs overlap; crossover N = 800 | harness check only (mock would read SUPPORTED) |
| H3 | claude-sonnet-5-5 | Multi-turn decay and state: At the longest chat, a rolling summary stays within 10 points of full context at <=50% of its tokens (W2); typed state slots are no less accurate than full context on superseded values at <=25% of its tokens (W4). | no data; no data | harness check only (mock would read NO DATA) |
| H4 | claude-sonnet-5-5 | Structured handoffs: A typed JSON handoff is no less accurate than an LLM-summary handoff and uses fewer tokens. | @20: typed - summary acc +0.12 [+0.00, +0.38], tokens 246 vs 1396 | harness check only (mock would read SUPPORTED) |
| H5 | claude-sonnet-5-5 | Output-side IDs: Answering with IDs instead of restating rows cuts output tokens >=5x and is at most 5 points less accurate (and lower end-to-end latency in the latency run). | ids - prose acc +0.00 [+0.00, +0.00] (n=8 items); output tokens/item 21 [17, 27] vs 268 [208, 353], CIs separate; prose uses x12.6 output tokens | harness check only (mock would read SUPPORTED) |
| H6 | claude-sonnet-5-5 | Query-aware vs query-independent compression: Query-aware pruning is more accurate than query-independent pruning at the same ratio; only the query-independent context can be prompt-cached. | no data | harness check only (mock would read NO DATA) |
| H7 | claude-sonnet-5-5 | Navigable index vs top-k retrieval: On 3-hop questions, index + fetch beats top-8 BM25 retrieval by >=15 points, at the price of extra calls. | no data | harness check only (mock would read NO DATA) |
| H8 | claude-sonnet-5-5 | Cache-aware layout: Putting the shared context in a cached prefix keeps accuracy (within 5 points) and halves cost per question on repeated questions over one corpus (and lowers TTFT in the latency run). | no data | harness check only (mock would read NO DATA) |

## Leaderboard

### w1_tabular (check_sonnet, size 800; frontier area 1.00)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | schema | 1.00 | 583 | 1.716 | - | yes |
| 2 | full:csv | 0.90 | 24045 | 0.037 | -0.050 |  |

### w5_handoff (check_sonnet, size 20; frontier area 0.88)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | typed | 0.88 | 246 | 3.561 | - | yes |
| 2 | summary:10 | 0.75 | 1396 | 0.537 | - |  |

### w1_tabular (main_haiku, size 2000; frontier area 0.96)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | schema | 0.96 | 584 | 1.648 | -0.009 | yes |
| 2 | full:csv | 0.94 | 59524 | 0.016 | -0.006 |  |

### w2_support (main_haiku, size 150; frontier area 0.73)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | full | 0.92 | 2418 | 0.379 | -0.015 | yes |
| 2 | toc | 0.92 | 4973 | 0.184 | 0.029 |  |
| 3 | window:1500 | 0.83 | 2341 | 0.356 | -0.042 | yes |
| 4 | rag:8 | 0.67 | 241 | 2.766 | -0.096 | yes |
| 5 | summary:10 | 0.67 | 3880 | 0.172 | -0.071 |  |

### w3_multihop (main_haiku, size 600; frontier area 0.41)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | cache | 1.00 | 21544 | 0.046 | 0.024 | yes |
| 2 | full | 1.00 | 21544 | 0.046 | 0.011 |  |
| 3 | lingua:0.3 | 0.79 | 6458 | 0.123 | - | yes |
| 4 | toc | 0.71 | 52878 | 0.013 | 0.004 |  |
| 5 | lingua_qi:0.3 | 0.50 | 6462 | 0.077 | - |  |
| 6 | rag:8 | 0.04 | 419 | 0.099 | -0.033 | yes |

### w4_agent (main_haiku, size 100; frontier area 0.96)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | window:1500 | 1.00 | 1728 | 0.579 | -0.025 | yes |
| 2 | typed | 0.96 | 625 | 1.534 | 0.033 | yes |
| 3 | full | 0.92 | 5916 | 0.155 | -0.023 |  |
| 4 | toc | 0.79 | 4030 | 0.196 | -0.036 |  |
| 5 | summary:10 | 0.79 | 6885 | 0.115 | -0.024 |  |
| 6 | rag:8 | 0.54 | 544 | 0.996 | -0.132 | yes |

### w5_handoff (main_haiku, size 60; frontier area 0.93)

| rank | strategy | acc | in tok | acc per 1k tok | decay slope (acc per doubling) | on frontier |
|---|---|---|---|---|---|---|
| 1 | full | 0.97 | 2386 | 0.405 | 0.030 | yes |
| 2 | lingua:0.3 | 0.93 | 760 | 1.228 | 0.021 | yes |
| 3 | typed | 0.90 | 241 | 3.730 | 0.010 | yes |
| 4 | summary:10 | 0.53 | 3837 | 0.139 | -0.089 |  |
| 5 | window:1000 | 0.00 | 546 | 0.000 | -0.256 |  |

## All cells

### Run `check_sonnet`

| workload | size | strategy | n | acc [95% CI] | in tok | out tok | calls | $/q | acc per 1k tok | p50 / p95 s | TTFT p50 | SLO hit | Pareto |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w1_tabular | 200 | full:csv | 16 | 1.00 [0.81, 1.00] | 6053 | 145 | 1 | 0.00034 | 0.165 | - | - | - | yes |
| w1_tabular | 800 | full:csv | 10 | 0.90 [0.60, 0.98] | 24045 | 6 | 1 | 0.00120 | 0.037 | - | - | - |  |
| w1_tabular | 800 | schema | 10 | 1.00 [0.72, 1.00] | 583 | 33 | 1 | 0.00004 | 1.716 | - | - | - | yes |
| w5_handoff | 20 | summary:10 | 8 | 0.75 [0.41, 0.93] | 1396 | 43 | 6 | 0.00015 | 0.537 | - | - | - |  |
| w5_handoff | 20 | typed | 8 | 0.88 [0.53, 0.98] | 246 | 6 | 1 | 0.00001 | 3.561 | - | - | - | yes |

`*` some items errored (refusal, budget stop or failed call); they count as wrong.

### Run `latency_haiku`

| workload | size | strategy | n | acc [95% CI] | in tok | out tok | calls | $/q | acc per 1k tok | p50 / p95 s | TTFT p50 | SLO hit | Pareto |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w1_tabular | 200 | full:csv | 60 | 0.87 [0.76, 0.93] | 6053 | 148 | 1 | 0.00068 | 0.143 | 0.66 / 3.59 | 0.42 | - | yes |
| w1_tabular | 2000 | full:csv | 10 | 1.00 [0.72, 1.00] | 59523 | 5 | 1 | 0.00595 | 0.017 | 1.56 / 1.65 | 1.53 | - |  |
| w1_tabular | 2000 | schema | 10 | 1.00 [0.72, 1.00] | 583 | 33 | 1 | 0.00007 | 1.714 | 0.54 / 0.56 | 0.31 | - | yes |
| w2_support | 150 | full | 10 | 1.00 [0.72, 1.00] | 2417 | 6 | 1 | 0.00024 | 0.414 | 0.37 / 0.40 | 0.33 | 1.00 | yes |
| w2_support | 150 | rag:8 | 10 | 0.70 [0.40, 0.89] | 240 | 6 | 1 | 0.00003 | 2.920 | 0.34 / 0.37 | 0.30 | 1.00 | yes |
| w2_support | 150 | summary:10 | 10 | 0.70 [0.40, 0.89] | 3869 | 120 | 16 | 0.00045 | 0.181 | 5.70 / 6.25 | 5.66 | 0.00 |  |
| w3_multihop | 600 | cache | 10 | 1.00 [0.72, 1.00] | 21544 | 6 | 1 | 0.00047 | 0.046 | 0.40 / 0.59 | 0.36 | - | yes |
| w3_multihop | 600 | full | 10 | 1.00 [0.72, 1.00] | 21544 | 6 | 1 | 0.00216 | 0.046 | 0.80 / 0.83 | 0.75 | - |  |
| w3_multihop | 600 | rag:8 | 10 | 0.00 [0.00, 0.28] | 420 | 3 | 1 | 0.00004 | 0.000 | 0.33 / 0.36 | 0.31 | - | yes |
| w3_multihop | 600 | toc | 10 | 0.60 [0.31, 0.83] | 52875 | 15 | 3 | 0.00530 | 0.011 | 2.14 / 2.80 | 2.10 | - |  |

`*` some items errored (refusal, budget stop or failed call); they count as wrong.

### Run `main_haiku`

| workload | size | strategy | n | acc [95% CI] | in tok | out tok | calls | $/q | acc per 1k tok | p50 / p95 s | TTFT p50 | SLO hit | Pareto |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w1_tabular | 200 | full:csv | 184 | 0.93 [0.88, 0.96] | 6054 | 137 | 1 | 0.00034 | 0.153 | - | - | - |  |
| w1_tabular | 200 | full:json | 24 | 1.00 [0.86, 1.00] | 15023 | 6 | 1 | 0.00075 | 0.067 | - | - | - |  |
| w1_tabular | 200 | rag:8 | 24 | 0.71 [0.51, 0.85] | 357 | 4 | 1 | 0.00002 | 1.982 | - | - | - | yes |
| w1_tabular | 200 | schema | 24 | 1.00 [0.86, 1.00] | 582 | 34 | 1 | 0.00004 | 1.718 | - | - | - | yes |
| w1_tabular | 2000 | full:csv | 400 | 0.94 [0.91, 0.96] | 59524 | 5 | 1 | 0.00298 | 0.016 | - | - | - |  |
| w1_tabular | 2000 | schema | 400 | 0.96 [0.94, 0.98] | 584 | 32 | 1 | 0.00004 | 1.648 | - | - | - | yes |
| w1_tabular | 50 | full:csv | 184 | 1.00 [0.98, 1.00] | 1598 | 101 | 1 | 0.00011 | 0.626 | - | - | - |  |
| w1_tabular | 50 | full:json | 24 | 0.96 [0.80, 0.99] | 3828 | 5 | 1 | 0.00019 | 0.250 | - | - | - |  |
| w1_tabular | 50 | rag:8 | 24 | 0.96 [0.80, 0.99] | 357 | 6 | 1 | 0.00002 | 2.683 | - | - | - | yes |
| w1_tabular | 50 | schema | 24 | 1.00 [0.86, 1.00] | 632 | 33 | 1 | 0.00004 | 1.583 | - | - | - | yes |
| w1_tabular | 800 | full:csv | 24 | 1.00 [0.86, 1.00] | 24046 | 6 | 1 | 0.00120 | 0.042 | - | - | - | yes |
| w1_tabular | 800 | full:json | 24 | 1.00 [0.86, 1.00] | 59942 | 6 | 1 | 0.00300 | 0.017 | - | - | - |  |
| w1_tabular | 800 | rag:8 | 24 | 0.25 [0.12, 0.45] | 361 | 4 | 1 | 0.00002 | 0.692 | - | - | - | yes |
| w1_tabular | 800 | schema | 24 | 0.96 [0.80, 0.99] | 584 | 32 | 1 | 0.00004 | 1.642 | - | - | - | yes |
| w2_support | 150 | full | 24 | 0.92 [0.74, 0.98] | 2418 | 6 | 1 | 0.00012 | 0.379 | - | - | - | yes |
| w2_support | 150 | rag:8 | 24 | 0.67 [0.47, 0.82] | 241 | 6 | 1 | 0.00001 | 2.766 | - | - | - | yes |
| w2_support | 150 | summary:10 | 24 | 0.67 [0.47, 0.82] | 3880 | 129 | 16 | 0.00023 | 0.172 | - | - | - |  |
| w2_support | 150 | toc | 24 | 0.92 [0.74, 0.98] | 4973 | 10 | 2 | 0.00025 | 0.184 | - | - | - |  |
| w2_support | 150 | window:1500 | 24 | 0.83 [0.64, 0.93] | 2341 | 6 | 1 | 0.00012 | 0.356 | - | - | - | yes |
| w2_support | 20 | full | 24 | 0.96 [0.80, 0.99] | 451 | 6 | 1 | 0.00002 | 2.127 | - | - | - |  |
| w2_support | 20 | rag:8 | 24 | 0.96 [0.80, 0.99] | 232 | 6 | 1 | 0.00001 | 4.137 | - | - | - | yes |
| w2_support | 20 | summary:10 | 24 | 0.88 [0.69, 0.96] | 658 | 17 | 3 | 0.00004 | 1.329 | - | - | - |  |
| w2_support | 20 | toc | 24 | 0.83 [0.64, 0.93] | 973 | 10 | 1.9 | 0.00005 | 0.856 | - | - | - |  |
| w2_support | 20 | window:1500 | 24 | 0.96 [0.80, 0.99] | 451 | 6 | 1 | 0.00002 | 2.127 | - | - | - |  |
| w2_support | 60 | full | 24 | 0.92 [0.74, 0.98] | 1054 | 6 | 1 | 0.00005 | 0.869 | - | - | - |  |
| w2_support | 60 | rag:8 | 24 | 1.00 [0.86, 1.00] | 233 | 6 | 1 | 0.00001 | 4.296 | - | - | - | yes |
| w2_support | 60 | summary:10 | 24 | 0.79 [0.60, 0.91] | 1658 | 63 | 7 | 0.00010 | 0.477 | - | - | - |  |
| w2_support | 60 | toc | 24 | 0.88 [0.69, 0.96] | 2247 | 10 | 2 | 0.00011 | 0.389 | - | - | - |  |
| w2_support | 60 | window:1500 | 24 | 0.92 [0.74, 0.98] | 1054 | 6 | 1 | 0.00005 | 0.869 | - | - | - |  |
| w3_multihop | 200 | cache | 24 | 1.00 [0.86, 1.00] | 7266 | 6 | 1 | 0.00006 | 0.138 | - | - | - | yes |
| w3_multihop | 200 | full | 24 | 0.96 [0.80, 0.99] | 7266 | 6 | 1 | 0.00036 | 0.132 | - | - | - |  |
| w3_multihop | 200 | rag:8 | 24 | 0.17 [0.07, 0.36] | 417 | 4 | 1 | 0.00002 | 0.400 | - | - | - | yes |
| w3_multihop | 200 | toc | 24 | 0.92 [0.74, 0.98] | 21099 | 19 | 3.5 | 0.00106 | 0.043 | - | - | - |  |
| w3_multihop | 50 | cache | 24 | 0.92 [0.74, 0.98] | 3033 | 6 | 1 | 0.00003 | 0.302 | - | - | - |  |
| w3_multihop | 50 | full | 24 | 0.96 [0.80, 0.99] | 3033 | 6 | 1 | 0.00015 | 0.316 | - | - | - | yes |
| w3_multihop | 50 | rag:8 | 24 | 0.17 [0.07, 0.36] | 413 | 4 | 1 | 0.00002 | 0.404 | - | - | - | yes |
| w3_multihop | 50 | toc | 24 | 0.71 [0.51, 0.85] | 6838 | 16 | 3.0 | 0.00035 | 0.104 | - | - | - |  |
| w3_multihop | 600 | cache | 24 | 1.00 [0.86, 1.00] | 21544 | 6 | 1 | 0.00016 | 0.046 | - | - | - | yes |
| w3_multihop | 600 | full | 24 | 1.00 [0.86, 1.00] | 21544 | 6 | 1 | 0.00108 | 0.046 | - | - | - |  |
| w3_multihop | 600 | lingua:0.3 | 24 | 0.79 [0.60, 0.91] | 6458 | 6 | 1 | 0.00032 | 0.123 | - | - | - | yes |
| w3_multihop | 600 | lingua_qi:0.3 | 24 | 0.50 [0.31, 0.69] | 6462 | 4 | 1 | 0.00005 | 0.077 | - | - | - |  |
| w3_multihop | 600 | rag:8 | 24 | 0.04 [0.01, 0.20] | 419 | 3 | 1 | 0.00002 | 0.099 | - | - | - | yes |
| w3_multihop | 600 | toc | 24 | 0.71 [0.51, 0.85] | 52878 | 16 | 3 | 0.00265 | 0.013 | - | - | - |  |
| w4_agent | 10 | full | 24 | 1.00 [0.86, 1.00] | 674 | 5 | 1 | 0.00003 | 1.483 | - | - | - |  |
| w4_agent | 10 | rag:8 | 24 | 1.00 [0.86, 1.00] | 554 | 5 | 1 | 0.00003 | 1.804 | - | - | - | yes |
| w4_agent | 10 | summary:10 | 24 | 0.88 [0.69, 0.96] | 807 | 29 | 2 | 0.00005 | 1.084 | - | - | - |  |
| w4_agent | 10 | toc | 24 | 0.92 [0.74, 0.98] | 786 | 9 | 2 | 0.00004 | 1.166 | - | - | - |  |
| w4_agent | 10 | typed | 24 | 0.83 [0.64, 0.93] | 610 | 5 | 1 | 0.00003 | 1.365 | - | - | - |  |
| w4_agent | 10 | window:1500 | 24 | 1.00 [0.86, 1.00] | 674 | 5 | 1 | 0.00003 | 1.483 | - | - | - |  |
| w4_agent | 100 | full | 24 | 0.92 [0.74, 0.98] | 5916 | 5 | 1 | 0.00030 | 0.155 | - | - | - |  |
| w4_agent | 100 | rag:8 | 24 | 0.54 [0.35, 0.72] | 544 | 4 | 1 | 0.00003 | 0.996 | - | - | - | yes |
| w4_agent | 100 | summary:10 | 24 | 0.79 [0.60, 0.91] | 6885 | 68 | 11 | 0.00036 | 0.115 | - | - | - |  |
| w4_agent | 100 | toc | 24 | 0.79 [0.60, 0.91] | 4030 | 8 | 1.8 | 0.00020 | 0.196 | - | - | - |  |
| w4_agent | 100 | typed | 24 | 0.96 [0.80, 0.99] | 625 | 5 | 1 | 0.00003 | 1.534 | - | - | - | yes |
| w4_agent | 100 | window:1500 | 24 | 1.00 [0.86, 1.00] | 1728 | 5 | 1 | 0.00009 | 0.579 | - | - | - | yes |
| w4_agent | 25 | full | 24 | 0.96 [0.80, 0.99] | 1547 | 5 | 1 | 0.00008 | 0.620 | - | - | - |  |
| w4_agent | 25 | rag:8 | 24 | 1.00 [0.86, 1.00] | 543 | 5 | 1 | 0.00003 | 1.842 | - | - | - | yes |
| w4_agent | 25 | summary:10 | 24 | 0.96 [0.80, 0.99] | 1780 | 42 | 3 | 0.00010 | 0.538 | - | - | - |  |
| w4_agent | 25 | toc | 24 | 0.96 [0.80, 0.99] | 1357 | 8 | 2.0 | 0.00007 | 0.706 | - | - | - |  |
| w4_agent | 25 | typed | 24 | 1.00 [0.86, 1.00] | 625 | 5 | 1 | 0.00003 | 1.600 | - | - | - |  |
| w4_agent | 25 | window:1500 | 24 | 0.96 [0.80, 0.99] | 1547 | 5 | 1 | 0.00008 | 0.620 | - | - | - |  |
| w4_agent | 50 | full | 24 | 0.96 [0.80, 0.99] | 3003 | 5 | 1 | 0.00015 | 0.319 | - | - | - |  |
| w4_agent | 50 | rag:8 | 24 | 0.88 [0.69, 0.96] | 549 | 5 | 1 | 0.00003 | 1.592 | - | - | - | yes |
| w4_agent | 50 | summary:10 | 24 | 0.92 [0.74, 0.98] | 3524 | 63 | 6 | 0.00019 | 0.260 | - | - | - |  |
| w4_agent | 50 | toc | 24 | 0.92 [0.74, 0.98] | 2389 | 9 | 2 | 0.00012 | 0.384 | - | - | - |  |
| w4_agent | 50 | typed | 24 | 0.96 [0.80, 0.99] | 626 | 5 | 1 | 0.00003 | 1.530 | - | - | - | yes |
| w4_agent | 50 | window:1500 | 24 | 0.71 [0.51, 0.85] | 1731 | 5 | 1 | 0.00009 | 0.409 | - | - | - |  |
| w5_handoff | 20 | full | 30 | 0.90 [0.74, 0.97] | 875 | 6 | 1 | 0.00005 | 1.028 | - | - | - |  |
| w5_handoff | 20 | lingua:0.3 | 30 | 0.97 [0.83, 0.99] | 318 | 6 | 1 | 0.00002 | 3.043 | - | - | - | yes |
| w5_handoff | 20 | summary:10 | 30 | 0.83 [0.66, 0.93] | 1391 | 44 | 6 | 0.00008 | 0.599 | - | - | - |  |
| w5_handoff | 20 | typed | 30 | 0.93 [0.79, 0.98] | 244 | 6 | 1 | 0.00001 | 3.824 | - | - | - | yes |
| w5_handoff | 20 | window:1000 | 30 | 0.90 [0.74, 0.97] | 875 | 6 | 1 | 0.00005 | 1.028 | - | - | - |  |
| w5_handoff | 6 | full | 30 | 0.87 [0.70, 0.95] | 342 | 6 | 1 | 0.00002 | 2.536 | - | - | - |  |
| w5_handoff | 6 | lingua:0.3 | 30 | 0.87 [0.70, 0.95] | 161 | 6 | 1 | 0.00001 | 5.377 | - | - | - | yes |
| w5_handoff | 6 | summary:10 | 30 | 0.83 [0.66, 0.93] | 471 | 13 | 2 | 0.00003 | 1.768 | - | - | - |  |
| w5_handoff | 6 | typed | 30 | 0.87 [0.70, 0.95] | 247 | 6 | 1 | 0.00001 | 3.510 | - | - | - |  |
| w5_handoff | 6 | window:1000 | 30 | 0.87 [0.70, 0.95] | 342 | 6 | 1 | 0.00002 | 2.536 | - | - | - |  |
| w5_handoff | 60 | full | 30 | 0.97 [0.83, 0.99] | 2386 | 6 | 1 | 0.00012 | 0.405 | - | - | - | yes |
| w5_handoff | 60 | lingua:0.3 | 30 | 0.93 [0.79, 0.98] | 760 | 6 | 1 | 0.00004 | 1.228 | - | - | - | yes |
| w5_handoff | 60 | summary:10 | 30 | 0.53 [0.36, 0.70] | 3837 | 97 | 16 | 0.00022 | 0.139 | - | - | - |  |
| w5_handoff | 60 | typed | 30 | 0.90 [0.74, 0.97] | 241 | 6 | 1 | 0.00001 | 3.730 | - | - | - | yes |
| w5_handoff | 60 | window:1000 | 30 | 0.00 [0.00, 0.11] | 546 | 3 | 1 | 0.00003 | 0.000 | - | - | - |  |

`*` some items errored (refusal, budget stop or failed call); they count as wrong.

## Figures

![check_sonnet_w1_tabular.png](check_sonnet_w1_tabular.png)
![check_sonnet_w5_handoff.png](check_sonnet_w5_handoff.png)
![latency_haiku_w1_tabular.png](latency_haiku_w1_tabular.png)
![latency_haiku_w2_support.png](latency_haiku_w2_support.png)
![latency_haiku_w3_multihop.png](latency_haiku_w3_multihop.png)
![main_haiku_w1_tabular.png](main_haiku_w1_tabular.png)
![main_haiku_w2_support.png](main_haiku_w2_support.png)
![main_haiku_w3_multihop.png](main_haiku_w3_multihop.png)
![main_haiku_w4_agent.png](main_haiku_w4_agent.png)
![main_haiku_w5_handoff.png](main_haiku_w5_handoff.png)
