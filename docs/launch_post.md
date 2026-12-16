# Your agent's context is a data structure. Benchmark it like one.

Every call an agent makes starts by rebuilding its context. The table goes in as CSV or JSON, the chat goes in whole or summarised, the documents go in all at once or a few at a time through retrieval. Those choices decide three things at once: how many tokens you pay for, how long the user waits, and whether the answer is right.

Databases settled this kind of argument with YCSB: fix the workloads, swap the storage engine. Agent context has no equivalent. Papers optimise one axis on one workload and leave practitioners guessing.

So I built **CtxFrontier**: a small, open benchmark that holds five agent workloads fixed and changes only how the context is represented.

## What it measures

The three axes are size, latency and quality, measured together on the same items:

- **Size**: billed input and output tokens per question, including every intermediate call a strategy makes.
- **Latency**: time to first token and end-to-end time, reported separately, because input tokens mostly cost prefill time and output tokens mostly cost decode time, and serving research shows the second is far more expensive per token.
- **Quality**: exact-match accuracy with 95% intervals. No LLM judge; every item has a computed gold answer.

For each workload and size, CtxFrontier draws the Pareto frontier: the strategies you cannot beat on both tokens and accuracy at once. The frontier is the result, not a single winner.

## Five workloads

1. **Tabular QA** over an orders table from 50 to 2,000 rows: lookups, counts, sums, "which customer spent most", "list the order IDs where…".
2. **Support chat** from 20 to 150 turns, where a customer's address or plan changes halfway and the question asks for the current one.
3. **Multi-hop documents**: person → company → city → river, hidden among distractors.
4. **A tool-using inventory agent** whose earlier tool results are superseded by later ones.
5. **A three-agent handoff**, where a fact from the first agent has to survive two handoffs.

All five are synthetic and seeded, so anyone can regenerate them exactly and no model has seen them.

## Eleven ways to build the context

Full context in four table formats; a sliding window; a cache-friendly layout; BM25 retrieval; a two-level retrieval tree; a navigable index the model reads and then fetches from; query-aware and query-independent compression; a rolling summary; typed state slots where the newest value wins; and a "schema card plus one query" strategy where the model writes one query in a small JSON query language and the harness runs it.

Each is a small Python class that yields requests; the harness does batching, caching, pricing, timing and logging the same way for all of them. Adding your own takes about ten lines.

## Eight bets, written down before the data

I wrote down eight hypotheses with thresholds before running a single real call, so the results can prove me wrong:

- CSV costs at most 60% of JSON's tokens without losing accuracy.
- At 2,000 rows, a schema card plus a harness-run query matches raw rows at a fraction of the tokens.
- A rolling summary of a long chat stays within 10 points of full context at half the tokens, and typed slots beat full context on facts that changed.
- A typed JSON handoff beats a prose summary handoff.
- Answering with IDs instead of restating rows cuts output tokens five-fold and makes answers faster.
- Query-aware compression is more accurate, but only query-independent compression can use the prompt cache.
- On three-hop questions, an index the model navigates beats top-8 retrieval by 15 points.
- Putting shared context in a cached prefix halves the cost per question without hurting accuracy.

Some of these have support in the literature. Some are guesses. All of them get a verdict: supported, refuted or inconclusive, and the inconclusive ones get reported too.

## Results

The first real runs cover two of the eight bets.

**Describe the table, don't paste it (H2).** On an 800-row orders table, Claude Haiku 5.5 answered all 30 questions correctly from a schema card plus a query the harness ran, against 12 of 30 when the raw CSV was pasted: a paired gap of 60 points [43, 77], using 1.8% of the input tokens. The raw-CSV arm got every lookup right and every count and sum wrong. Both arms had the same 2,000-token output cap and no answer was cut off. Sonnet 5.5 showed the same 60-point gap on 10 questions. There is a catch. On 10 questions its query language can't express (medians, percentages, an OR condition, the order furthest from the mean), the schema arm got none right: it said it couldn't answer 8 times and wrote 2 wrong queries anyway. Raw CSV did barely better, 1 of 10. So "describe the table" wins when the question fits the query tool you give the model. At 2,000 rows, the size I pre-registered, the first run is not a fair test: most raw-CSV answers hit a 400-token output cap and were scored wrong, so I don't report that gap as an effect. In a separate timed run (15 questions per arm), the schema arm answered in 0.51 s median against 3.37 s for raw CSV. Time to first token was about the same; the difference is the 800-odd tokens raw CSV writes while working through the rows.

**Answer with IDs, not prose (H5).** With equal caps, prose answers used 3.4× the output tokens of ID lists, which misses my 5× bet, and took about twice as long end to end (2.13 s vs 0.93 s median) with the same time to first token. Accuracy was a wash at 30 pairs (0.60 vs 0.57, interval far too wide to call).

The other six bets were not run. Here is every cell that was measured:

| cell | model | arms | accuracy [Wilson 95%] | paired difference | tokens and latency | data |
|---|---|---|---|---|---|---|
| H2, W1 @800 rows, in-DSL questions, n = 30 per arm | Haiku 5.5 | schema card vs raw CSV | 1.00 [0.89, 1.00] vs 0.40 [0.25, 0.58] | +0.60 [+0.43, +0.77] | input 826 vs 45,414; output 56 vs 847 per question | [`h2_clean_haiku/`](../results/real/h2_clean_haiku/) |
| H2, W1 @800 rows, in-DSL questions, n = 10 per arm | Sonnet 5.5 | schema card vs raw CSV | 1.00 [0.72, 1.00] vs 0.40 [0.17, 0.69] | +0.60 [+0.30, +0.90] | output 52 vs 382 per question | [`check_sonnet/`](../results/real/check_sonnet/) |
| H2 latency, W1 @800 rows, sequential, n = 15 per arm | Haiku 5.5 | schema card vs raw CSV | 1.00 [0.80, 1.00] vs 0.33 [0.15, 0.58] | latency −2.72 s [−3.67, −1.75] | total p50 0.51 vs 3.37 s; TTFT p50 0.38 vs 0.44 s; no prompt caching | [`h2_latency_haiku/`](../results/real/h2_latency_haiku/) |
| H2, W1 @800 rows, out-of-DSL questions, n = 10 per arm | Haiku 5.5 | schema card (open) vs raw CSV | 0.00 [0.00, 0.28] vs 0.10 [0.02, 0.40] | −0.10 [−0.30, 0.00] | schema abstained 8/10 and forced 2 wrong queries; raw CSV gave 9 answers (8 wrong) and replied "UNKNOWN" once | [`h2_outdsl_haiku/`](../results/real/h2_outdsl_haiku/), [`reply_kinds.md`](../results/real/h2_outdsl_haiku/reply_kinds.md) |
| H5, W1 @200 rows, id-list questions, n = 30 pairs | Haiku 5.5 | IDs vs prose | 0.60 [0.42, 0.75] vs 0.57 [0.39, 0.73] | prose minus IDs −0.03 [−0.30, +0.23]; latency +1.04 s [+0.83, +1.28] | output 169 vs 582 (3.4×); total p50 0.93 vs 2.13 s; same TTFT | [`latency_haiku/`](../results/real/latency_haiku/) |

## Running it yourself

CtxFrontier runs entirely in GitHub Actions. Add your API key as a repository secret, click "Run workflow" on a one-call smoke test, then on the benchmark. The workflow caches every response, keeps a cumulative budget ledger and uploads the logs, plots and report as artifacts. A rerun costs nothing.

One honest caveat: hosted runners add network latency that varies between runs, so latency numbers are only comparable within one run. Token counts and accuracy are not affected.

## What this is not

It is not a model leaderboard, and its tree and compression strategies are lexical stand-ins, not RAPTOR or LLMLingua. It does not name a best strategy; it shows which ones are not dominated, at what size, on which kind of work.

## Try it, break it, add to it

The repo (https://github.com/pavankalyan-Maturi/ctxfrontier), the technical report and the research notes behind every claim are open: code under MIT, text and run outputs under CC BY 4.0. If you have a context strategy you believe in, write the class, run the workflow and send the frontier plot. If one of my eight bets is wrong, I want to know which one, and by how much.
