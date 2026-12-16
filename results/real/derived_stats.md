# Derived statistics (computed by scripts/derived_stats.py from results/real/)

## 1. Exact McNemar tests on paired correctness

Two-sided exact binomial test on the discordant pairs. Pairs are the same question asked to both arms.

| run | arm A | arm B | pairs | both right | both wrong | only A right | only B right | exact p |
|---|---|---|---|---|---|---|---|---|
| h2_clean_haiku | full:csv | schema | 30 | 12 | 0 | 0 | 18 | 7.63e-06 |
| check_sonnet | full:csv | schema | 10 | 4 | 0 | 0 | 6 | 0.0312 |
| latency_haiku | ids | prose | 30 | 9 | 4 | 9 | 8 | 1.0000 |

## 2. Latency decomposition of the timed runs

Decode time = total latency minus TTFT, per call. Per-token decode = decode time / output tokens. Means over calls; one call per question in both runs.

| run | arm | calls | output tok mean | TTFT mean s | decode mean s | total mean s | decode share of total | decode ms / output token (median) |
|---|---|---|---|---|---|---|---|---|
| h2_latency_haiku | full:csv | 15 | 822 | 0.445 | 2.810 | 3.255 | 86% | 3.44 |
| h2_latency_haiku | schema | 15 | 57 | 0.403 | 0.137 | 0.539 | 25% | 2.37 |
| h2_latency_haiku | gap full:csv minus schema | | | +0.042 | +2.674 | +2.716 | decode 98% of the gap | |
| latency_haiku | ids | 30 | 169 | 0.458 | 0.630 | 1.087 | 58% | 3.50 |
| latency_haiku | prose | 30 | 582 | 0.444 | 1.688 | 2.132 | 79% | 2.86 |
| latency_haiku | gap ids minus prose | | | +0.013 | -1.058 | -1.045 | decode 101% of the gap | |

Least-squares fit of total latency on output tokens, over all timed calls of a run (both arms):

| run | calls | intercept s | ms per output token | R² |
|---|---|---|---|---|
| h2_latency_haiku | 30 | 0.386 | 3.44 | 1.00 |
| latency_haiku | 60 | 0.567 | 2.78 | 0.93 |

## 3. Cost per question at list price (with Batch API discount where used)

| run | arm | questions | total $ | $ per question | $ per 1,000 questions | $ per correct answer |
|---|---|---|---|---|---|---|
| h2_clean_haiku | full:csv | 30 | 0.074472 | 0.002482 | 2.48 | 0.006206 |
| h2_clean_haiku | schema | 30 | 0.001661 | 0.000055 | 0.06 | 0.000055 |
| h2_clean_haiku | all arms vs ledger | | 0.076133 | ledger 0.076134 | | |
| check_sonnet | full:csv | 10 | 0.473222 | 0.047322 | 47.32 | 0.118306 |
| check_sonnet | schema | 10 | 0.010857 | 0.001086 | 1.09 | 0.001086 |
| check_sonnet | all arms vs ledger | | 0.484079 | ledger 0.484079 | | |
| h2_latency_haiku | full:csv | 15 | 0.074289 | 0.004953 | 4.95 | 0.014858 |
| h2_latency_haiku | schema | 15 | 0.001664 | 0.000111 | 0.11 | 0.000111 |
| h2_latency_haiku | all arms vs ledger | | 0.075953 | ledger 0.075953 | | |
| h2_outdsl_haiku | full:csv | 10 | 0.025809 | 0.002581 | 2.58 | 0.025809 |
| h2_outdsl_haiku | schema:open | 10 | 0.000690 | 0.000069 | 0.07 | n/a (0 correct) |
| h2_outdsl_haiku | all arms vs ledger | | 0.026499 | ledger 0.026499 | | |
| latency_haiku | ids | 30 | 0.036570 | 0.001219 | 1.22 | 0.002032 |
| latency_haiku | prose | 30 | 0.042826 | 0.001428 | 1.43 | 0.002519 |
| latency_haiku | all arms vs ledger | | 0.079395 | ledger 0.079395 | | |

## 4. H5 output-token ratio (prose over IDs, ratio of means)

Pairs: 30. Ratio 3.44x, paired bootstrap 95% interval [2.80, 4.43] (2,000 resamples over questions, seed 0). Pre-registered threshold: 5x.
