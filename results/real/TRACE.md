# Where each reported number comes from

Every result number in the README "Results so far" (including the leaderboard), the paper's abstract, Section 1 (Introduction), Section 4 (Deviations from pre-registration), Section 5 (Results), Section 6 (Limitations) and Appendix B (Budget overrun), `paper/positioning.md` "First results" and `docs/launch_post.md` "Results" traces to a file here.

| numbers | file |
|---|---|
| H2 @800 Haiku and Sonnet: accuracy, Wilson CIs, truncated counts, input and output tokens, paired differences, per-question-type counts and CIs | `cell_metrics.md` (from `h2_clean_haiku/outcomes.jsonl`, `check_sonnet/outcomes.jsonl`, `*/calls.jsonl`) |
| H2 latency (Haiku, 15 per arm): accuracy, TTFT and latency p50/p95, paired differences, 822 vs 57 output tokens | `cell_metrics.md` (from `h2_latency_haiku/`) |
| Out-of-DSL test: accuracy, CIs, abstentions, output tokens, paired difference | `cell_metrics.md` (from `h2_outdsl_haiku/`) |
| Out-of-DSL forced queries (2, both medians via `list`, both wrong) and per-question answers | `h2_outdsl_haiku/reply_kinds.md` |
| No prompt caching: cache_read_input_tokens = 0 and cache_creation_input_tokens = 0 on every call | `*/calls.jsonl` (`usage` field) |
| H5: accuracy, CIs, output tokens, TTFT and latency p50/p95, paired differences, 3.4x and 1.96x ratios, +20 input tokens | `cell_metrics.md` (from `latency_haiku/`) |
| Derived: 1.8% (826 / 45,414), 7% (56 / 847), 15x (847 / 56), 55x fewer input tokens (45,414 / 826), "12 of 30" (0.40 x 30), "4/22" and "0/15" (per-type sums) | computed from `cell_metrics.md` |
| 2,000 rows: 299/400 truncated (75%), 0.27 as scored, 0.96 on n = 101 finished, caps 400 vs 300 | `main_haiku/truncation.md` |
| About 113K tokens per 2,000-row CSV prompt, 1.90x tokens vs the chars/3 estimate, 199 calls over 100K costing $5.68 (92.3%), $6.16 main-run cost | `main_haiku/token_audit.md` |
| Total spend $6.90 ($6.900215), per-run costs | `ledger-anthropic.jsonl` (`cell_metrics.md` header) |
| Exact McNemar tests: H2 Haiku 30 pairs, discordant 18 vs 0, p = 7.63e-06 (7.6 × 10⁻⁶); H2 Sonnet 10 pairs, 6 vs 0, p = 0.0312; H5 30 pairs, ids-only 9 vs prose-only 8, both right 9, both wrong 4, p = 1.0000 | `derived_stats.md` section 1, computed by `scripts/derived_stats.py` from `h2_clean_haiku/`, `check_sonnet/` and `latency_haiku/outcomes.jsonl` |
| Latency decomposition (TTFT vs decode = total − TTFT, means per call): H2 raw CSV 0.445 / 2.810 / 3.255 s (decode 86%), schema 0.403 / 0.137 / 0.539 s (25%), gap 2.716 s of which decode 98%; H5 IDs 0.458 / 0.630 / 1.087 s, prose 0.444 / 1.688 / 2.132 s, gap 1.045 s of which decode 101%; ms per output token; OLS fits (H2: 0.386 s + 3.44 ms/token, R² 1.00; H5: 0.567 s + 2.78 ms/token, R² 0.93) | `derived_stats.md` section 2, from `h2_latency_haiku/calls.jsonl` and `latency_haiku/calls.jsonl` |
| Cost per question, per 1,000 questions and per correct answer (e.g. H2 Haiku $0.06 vs $2.48 per 1,000; Sonnet $1.09 vs $47.32; H5 $1.22 vs $1.43); each run's total checked against its ledger phases | `derived_stats.md` section 3, from `*/outcomes.jsonl` (`cost_usd`) and `ledger-anthropic.jsonl` |
| H5 output-token ratio 3.44x (ratio of means), paired bootstrap interval [2.80, 4.43] (2,000 resamples, seed 0) | `derived_stats.md` section 4, from `latency_haiku/outcomes.jsonl` |
| Out-of-DSL raw CSV: 9 answers, 8 wrong, 1 "UNKNOWN" reply (scored wrong, not an abstention) | `h2_outdsl_haiku/reply_kinds.md` |

Numbers in those sections that do **not** come from this folder:

- Pre-registration plan figures in paper Section 4 (Deviations table), Appendix A and Appendix B and in README "Running the real benchmark": H2 400 items at 2,000 rows, H5 160 pairs, Sonnet check 92 calls, output caps 400 (raw CSV / IDs) and 300 (schema) in `main_haiku`, plan ≈ $2.80, "$4.00 at worst under a $4.50 stop", the −5-point non-inferiority margin and the 5× token threshold. These are from the pre-registration and from `ctxfrontier plan` output at the time, not results. `trace_check.py` lists 160 and −5 as plan figures instead of failing on them.
- "Haiku 5.5's 100K-token tier, priced 5 times higher": Anthropic's pricing page (cited in the paper, accessed 2026-12-15), encoded in `ctxfrontier/pricing.py` line 14.
- "95K tokens" and "$0.25 chunks": `MAX_ACTUAL_TOKENS` and `CHUNK_USD`, `ctxfrontier/runner.py` lines 37 and 38.

`python scripts/trace_check.py` re-checks this mechanically: it lists every number in those sections that does not appear (as printed or rounded) in a file here. It is a necessary check, not a sufficient one: a number can match by coincidence, so the table above is the mapping.
