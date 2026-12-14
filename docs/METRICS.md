# Metrics

| metric | definition |
|---|---|
| accuracy | share of items scored correct; 95% Wilson interval |
| input tokens | mean billed input tokens per question, summed over all calls the strategy made (cache reads and writes reported separately) |
| output tokens | mean billed output tokens per question |
| calls per question | number of API calls per question |
| cost per question | list price in USD, Batch discount and cache multipliers applied |
| TTFT | time to first streamed token, latency run only; p50 and p95 |
| latency | end-to-end time per question across all calls, latency run only; p50 and p95 |
| SLO hit rate | W2 only: share of questions with TTFT ≤ 1.5 s |
| Pareto frontier | per workload and size: strategies not beaten on both mean input tokens (lower) and accuracy (higher) |
| frontier area | area under the frontier's step curve over log(tokens), normalised to [0, 1] by the token range; higher is better |
| quality per 1k tokens | accuracy ÷ (input tokens / 1000) |
| degradation slope | OLS slope of accuracy against log2(size): accuracy lost per doubling of the context |
| paired difference | for hypothesis tests, accuracy difference between two strategies on the same items, with a paired bootstrap 95% interval (2,000 resamples, seed 0) |

## Hypothesis verdicts

Each hypothesis states a threshold before any real data exists (see `ctxfrontier/hypotheses.py`):

- **SUPPORTED**: the interval for the difference is entirely on the predicted side of the threshold, and any token condition holds.
- **REFUTED**: the interval is entirely on the other side.
- **INCONCLUSIVE**: the interval crosses the threshold (usually: more items needed).
- **MIXED**: sizes or sub-conditions disagree.
- **NO DATA**: the cells were not run.

Reports built from mock runs print every verdict as "harness check only".

## Validity checks built in

- Separate dev and test seeds; configs use `test`.
- The oracle that drives the mock is never sent to the API (tested).
- Each response is cached with its full request, so a rerun reproduces scores exactly.
- Refusals and failed calls are logged as their own outcome, not silently scored wrong.
- Latency is measured with sequential streaming calls in a separate run, so batch queueing never pollutes timings.
- No LLM judge: every workload has exact gold answers, so judge calibration is not needed. The Sonnet check run tests whether the Haiku findings hold on a second model.
