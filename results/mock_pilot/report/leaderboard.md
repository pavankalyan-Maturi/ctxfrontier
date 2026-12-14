# CtxFrontier leaderboard

> **MOCK BACKEND: these numbers test the harness only. They are NOT measurements of any model.**
> Real results are pending the GitHub Actions run (see README).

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
