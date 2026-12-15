# Where each reported number comes from

Every result number in the README "Results so far", paper Sections 7 and 8 and the abstract, `paper/positioning.md` "First results" and `docs/launch_post.md` "Results" traces to a file here.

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

Numbers in those sections that do **not** come from this folder:

- "$4.00 at worst under a $4.50 stop" (paper Section 8, abstract): the pre-run plan, from `ctxfrontier plan` output at the time; also in README "Running the real benchmark" and paper Section 5 "Planned matrix".
- "Haiku 5.5's 100K-token tier, priced 5 times higher": Anthropic's pricing page (cited in the paper, accessed 2026-12-15), encoded in `ctxfrontier/pricing.py` line 14.
- "95K tokens" and "$0.25 chunks": `MAX_ACTUAL_TOKENS` and `CHUNK_USD`, `ctxfrontier/runner.py` lines 37 and 38.

`python scripts/trace_check.py` re-checks this mechanically: it lists every number in those sections that does not appear (as printed or rounded) in a file here. It is a necessary check, not a sufficient one: a number can match by coincidence, so the table above is the mapping.
