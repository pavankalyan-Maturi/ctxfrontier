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

Full context in four table formats; a sliding window; a cache-friendly layout; BM25 retrieval; a two-level retrieval tree; a navigable index the model reads and then fetches from; query-aware and query-independent compression; a rolling summary; typed state slots where the newest value wins; and a "schema card plus code" strategy where the model writes a query and the harness runs it.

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

**Results are pending.** The harness, tests and a mock backend are done, and the full real run is planned at about $2.80 at list prices ($4.00 at worst), with a hard stop at $4.50. When the run finishes, this section gets the leaderboard and the eight verdicts, copied from the generated report and not edited.

[Leaderboard: paste `leaderboard.md` from the workflow artifact.]

[Verdicts: paste the Hypotheses table from `report.md`.]

## Running it yourself

CtxFrontier runs entirely in GitHub Actions. Add your API key as a repository secret, click "Run workflow" on a one-call smoke test, then on the benchmark. The workflow caches every response, keeps a cumulative budget ledger and uploads the logs, plots and report as artifacts. A rerun costs nothing.

One honest caveat: hosted runners add network latency that varies between runs, so latency numbers are only comparable within one run. Token counts and accuracy are not affected.

## What this is not

It is not a model leaderboard, and its tree and compression strategies are lexical stand-ins, not RAPTOR or LLMLingua. It does not name a best strategy; it shows which ones are not dominated, at what size, on which kind of work.

## Try it, break it, add to it

The repo, the technical report and the research notes behind every claim are open under Apache-2.0. If you have a context strategy you believe in, write the class, run the workflow and send the frontier plot. If one of my eight bets is wrong, I want to know which one, and by how much.
