# CtxFrontier: positioning for publication

Checked on 2026-12-14. Every paper, venue and name below was read at its source page on that date unless marked otherwise. No model results exist yet; everything about outcomes is a plan or an assumption.

## 1. The two closest 2026 papers

- **Beyond Token Savings: A Systematic Study of Context Compression in LLM Agents.** Ritul Satish, Prasoon Sinha, Akiho Kawada, Neeraja J. Yadwadkar. arXiv [2609.32961](https://arxiv.org/abs/2609.32961) (September 2026). Called BTS below.
- **BudgetBench: A Budget-Tiered Protocol and Pilot Harness for Memory Strategy Evaluation in Local LLM Agents.** Aditya Karnam Gururaj Rao, Arjun Jaggi. arXiv [2609.13149](https://arxiv.org/abs/2609.13149) (July 2026, revised September 2026). Code: [github.com/aviskaar/budgetbench](https://github.com/aviskaar/budgetbench).

### Side by side

| | Beyond Token Savings | BudgetBench | CtxFrontier |
|---|---|---|---|
| Question asked | Which compression policy, triggered when, keeps a coding agent working with fewer tokens? | How do memory strategies rank when the per-call input budget is fixed at 2K–32K tokens? | For the same information, which context representation is cheapest, fastest and still correct, per workload and size? |
| Workloads | SWE-bench Verified (100 issues), Terminal-Bench 1.0 (40 tasks): real coding agents | Memory QA tasks, a synthetic set and LongMemEval (500 items) | 5 synthetic workloads: tabular QA, support chat, multi-hop documents, tool trace, 3-agent handoff |
| What varies | 65 policies: truncation, tool-result clearing, summaries, partial and stacked variants; trigger threshold and depth | Strategy × budget tier: truncation, summary buffer, episodic RAG, lean retrieval, checkpoint, full context | 11 representations: 4 table formats, schema card + harness-run query, BM25, index + fetch, summary, typed slots, lexical compression, cache layout; plus IDs vs prose output |
| Models | 3 open-weight models on vLLM | Small local models, plus hosted models on some tasks (including gpt-4o-mini on LongMemEval) | Claude Haiku 5.5, with a small Claude Sonnet 5.5 check |
| Latency | End-to-end wall clock per run | Wall clock per cell, labelled diagnostics | Time to first token and total time from a separate sequential streaming run |
| Caching | Prefix caching disabled for one model; caching only in the cost model | Not measured | Cache layout is a strategy; cache-read tokens logged per call |
| Pareto frontier | No (scatter plots and rankings) | No; the authors say missing cells make it ambiguous | Yes, per workload and size, with a normalized frontier area (DolphinBench, below, has one frontier across configurations) |
| Scale and rigour | About 35,000 runs, 3 repeats, task-level bootstrap CIs | 50–500 items per task, bootstrap and Wilson CIs | About 3,300 episodes planned, $2.80 estimate ($4.00 upper bound), Wilson and paired bootstrap CIs |

**What they have that CtxFrontier does not.** BTS runs real coding agents on public benchmarks at a scale CtxFrontier cannot match on $5, and it shows a real-world finding (cutting tokens to about a third can make runs 20–80% longer). BudgetBench uses real long-memory data (LongMemEval) and open models that anyone can rerun locally. CtxFrontier's workloads are synthetic, it uses one provider's hosted models, and it measures context size as billed input tokens because KV memory is not visible through a hosted API.

**What CtxFrontier adds.** Representation as the only variable across five structurally different kinds of agent work (tables, chat, documents, tool traces, handoffs), output form as a measured variable, cache layout as a strategy, time to first token separated from total time, and frontiers per workload and size. Neither paper covers tabular context, schema + code, output form, cache layout or multi-agent handoff.

### A third paper to acknowledge

**DolphinBench: Mapping the Pareto Frontier of Agent Memory.** Soumil Rathi, Deshraj Yadav, Taranjeet Singh (Mem0). arXiv [2609.24971](https://arxiv.org/abs/2609.24971) (September 2026). I read the full text on 2026-12-14 (arXiv HTML: construction, grading, results, limitations). It builds three synthetic knowledge-work personas with about 500K tokens of history each and 200 tasks per persona, graded on the agent's tool calls, and compares whole configurations: harness × agent model × memory system (built-in, Mem0, Honcho, Hindsight, Supermemory). In its words: "Evaluating each configuration on all three metrics lets DolphinBench map the Pareto frontier and helps users choose the configuration that best matches their accuracy, cost, and latency requirements," and "Every submission must report accuracy, total cost across ingestion and testing, and median task latency." Latency is "the median time per test, including tool use."

**Overlap:** it does map an accuracy, cost and latency frontier, so a claim that CtxFrontier is first to report frontiers would be wrong. **Difference:** DolphinBench draws one frontier across whole agent configurations at a fixed history length, with point values in its results table. I found no variation in history size, no per-workload frontier, no time-to-first-token split, no tables, output form, cache layout or handoffs, and no pre-registered thresholds.

## 2. Contribution statement

Each bullet is something none of BTS, BudgetBench or DolphinBench does, and each can be checked in the repository.

1. **Representation is the controlled variable across five structurally different agent workloads.** The same items are served as raw tables in four formats, a schema card with a harness-executed query, BM25 retrieval, an index the model navigates, rolling summaries, typed state slots, lexical compression and a cache-aware layout, through one interface where strategies never call the API (`ctxfrontier/strategies/`, `ctxfrontier/workloads/`). Neither paper has tabular context, schema + code, cache layout or a multi-agent handoff workload.
2. **Output form and time to first token are measured, not just input tokens and wall clock.** Each id-list question is asked twice on the same context, once answered as IDs and once as prose, and a separate sequential streaming run records time to first token and total time per strategy, with cache-read tokens logged per call (`configs/latency_haiku.toml`, H5 and H8). Both papers report only end-to-end wall clock, and neither treats output form or prompt caching as a variable.
3. **Frontiers that move with context size, per workload, scored against pre-registered hypotheses.** For every (workload, size) the report gives the non-dominated representations on billed input tokens and accuracy, how the normalized frontier area changes as the context grows, and verdicts on eight hypotheses whose thresholds are fixed in `ctxfrontier/hypotheses.py` before any real data (SUPPORTED, REFUTED or INCONCLUSIVE from Wilson and paired-bootstrap intervals). DolphinBench maps one accuracy, cost and latency frontier across whole agent configurations (harness, model and memory system) at a fixed history length; CtxFrontier holds model and harness fixed and traces how the frontier shifts with size inside each workload. BTS ranks policies without a frontier, and BudgetBench says its frontier is ambiguous.

Bullet 3 was narrowed after reading DolphinBench in full: it no longer claims the frontier as such, only frontiers that move with size per workload, with pre-registered verdicts. It is still the weakest of the three, because DolphinBench is close in framing.

## 3. Hypotheses ranked by headline value, and the run design

### Ranking

| rank | hypothesis | why |
|---|---|---|
| 1 | **H2** Schema card + harness-run query vs 2,000 raw rows, with the crossover size | None of the three papers touches tables. It is directly actionable ("describe the table, don't paste it"), the likely effect at 2,000 rows is large, and the crossover curve is a figure people reuse. Table-QA work already shows code execution helps on large tables, so the new part is the token, latency and accuracy frontier, not the direction. |
| 2 | **H5** Answering with IDs vs restating rows | Output form is absent from all three papers, and decode time dominates latency, so it speaks to the latency axis they measure only end to end. The token effect is near certain; the publishable parts are the size of the latency gap and whether accuracy holds. Risk: reviewers may call it obvious unless the latency numbers are large. |
| 3 | H4 Typed JSON handoff vs summary handoff | New workload type, but synthetic and probably a small effect. |
| 4 | H8 Cache-aware layout | Practical, but the cost halving follows from list prices and "Don't Break the Cache" (2601.06007) already covers caching for agents. TTFT on a hosted API is the new part. |
| 5 | H7 Index + fetch vs top-8 BM25 on 3-hop questions | Agentic retrieval vs RAG is well studied. |
| 6 | H3 Summaries and typed slots vs full context | Overlaps BTS directly. |
| 7 | H6 Query-aware vs query-independent compression | Uses a lexical stand-in, not LLMLingua, so it says little about the published method. |
| 8 | H1 CSV vs JSON | Table-format effects are already reported. |

### Power design for the top two

The aim is that the two arms' 95% intervals do not overlap **if the real effect is at least as large as assumed**. That depends on the real effect, which nobody knows before the run. The report now prints both arms' intervals and says "separate" or "overlap", so the outcome is visible either way.

**H2 (schema card vs raw CSV at 2,000 rows).** Target: the two arms' Wilson 95% intervals separate when the true accuracy gap is about 10 points, on lookup, count, sum and argmax questions. How many items that needs depends on where the two rates sit, so I computed the first n after which the intervals stay apart with the repo's own `wilson()`:

| rates (raw CSV vs schema card, either order) | items needed |
|---|---|
| 0.85 vs 0.95 | 137 |
| 0.75 vs 0.85 | 259 |
| 0.65 vs 0.75 | 328 |
| 0.55 vs 0.65 | 377 |
| 0.50 vs 0.60 | 388 |
| 0.45 vs 0.55 (hardest case) | 400 |

Design: **400 items, 1 repeat** (it was 100 items × 2 repeats). That separates a 10-point gap wherever the rates sit; near 0.45–0.55 it is exactly at the edge, and above 0.80 it resolves gaps of 6–8 points. Repeats were dropped because the item, not the repeat, is the unit of the interval: averaging repeats per item does not shrink it much, and 400 single items cost the same as 200 doubled ones. The paired bootstrap on the difference is tighter still, since both arms answer the same items. If the real gap is under about 10 points, the intervals can overlap, and the report says so.

**H5 (IDs vs prose).** Assumed effect: prose uses at least 5× the output tokens of IDs. At that size the output-token intervals separate at any n used here (the mock run, which is not evidence about models, shows 20 vs 251 tokens per item). Accuracy is a non-inferiority test with a 5-point margin: at n = 160 the interval half-width is about 0.05 when 5% of items flip in each direction, so it reads SUPPORTED only if flips are rarer than that and the mean gap is near zero. Design: **160 paired items (80 at 50 rows, 80 at 200), 1 repeat**, plus **30 sequential latency pairs**. For H5, new items narrow the interval more than repeats do, because answers are short and paired.

One criterion changed: H5's accuracy margin went from 0 to 5 points, to match H1, H2 and H8. With a 0 margin a true tie could never read SUPPORTED. No real data exists, so this is still before registration.

To pay for this, low-ranked cells were trimmed: Markdown tables and the 2,000-row format comparison dropped, W2 and W3 down to 24 items and fewer strategies, LLMLingua-style compression only at the largest corpus, and the Sonnet check moved from H7 to H5.

### Revised plan (from `ctxfrontier plan`, list prices, Batch discount on quality runs)

| run | calls | estimate | upper bound |
|---|---|---|---|
| main_haiku | 5,092 | $2.03 | $2.87 |
| latency_haiku | 325 | $0.27 | $0.38 |
| check_sonnet (H2, H5, H4) | 92 | $0.50 | $0.75 |
| **total** | | **$2.80** | **$4.00** |

The H2 cell alone is $1.21 of the main run (800 episodes, 400 of them pasting about 60K tokens of CSV). The worst case, every run at its upper bound, is $4.00, which leaves $0.50 below the $4.50 auto-stop; no other cell had to be trimmed. The earlier plan was $2.18 (upper bound $3.18). The $5.00 hard cap is unchanged.

### First results (2026-12-15)

- **H2, clean run at 800 rows** (Haiku 5.5, 30 distinct questions per arm, equal 2,000-token cap, no truncation): schema card 1.00 [0.89, 1.00] vs raw CSV 0.40 [0.25, 0.58], paired +0.60 [+0.43, +0.77], at 1.8% of the input tokens. Raw CSV fails counts and sums (0/15), not lookups (8/8). Sonnet 5.5 (n = 10) agrees: +0.60 [+0.30, +0.90]. A separate sequential Haiku run (15 per arm) puts the schema arm at 0.51 s median end to end against 3.37 s for raw CSV (paired −2.72 s [−3.67, −1.75]), with the same TTFT.
- **H2 outside the query language** (Haiku, 10 questions per arm: median, percentage, OR condition, furthest from the mean): schema card 0/10 (8 CANNOT_ANSWER, 2 wrong forced queries) vs raw CSV 1/10, paired −0.10 [−0.30, 0.00]. The schema win is conditional on the question fitting the query language.
- **H2 at 2,000 rows** (the designed size, main run) is not a clean test: unequal caps (400 vs 300), 75% of raw-CSV answers truncated and scored wrong, prompts about 113K tokens. As scored 1.00 vs 0.27; this is not reported as an effect. The 400-item power design above was not achieved: the generator produced 199 distinct questions, and the clean run used 30.
- **H5 under equal caps** (Haiku 5.5, 200 rows, 30 pairs, sequential streaming): prose uses 3.4× the output tokens (short of the 5× threshold), takes about 2× the end-to-end time (+1.04 s [+0.83, +1.28]) with the same TTFT, and accuracy is inconclusive (−0.03 [−0.30, +0.23]).

Details and tables: README "Results so far" and paper Section 5.

## 4. Venues

Checked on 2026-12-14 at the venue's own site unless noted. All times are AoE.

| venue | track | deadline | status | source |
|---|---|---|---|---|
| ICML 2027 | Main track, contribution type "Datasets, Evaluations and Benchmarks" (no separate track) | Abstract Jan 14, 2027; full paper Jan 22, 2027 | Posted | [icml.cc call for papers](https://icml.cc/Conferences/2027/CallForPapers) |
| ICLR 2027 workshops (Apr 29–30, 2027) | Workshop papers | ICLR suggests Feb 1, 2027; each workshop sets its own | Accepted workshop list not on iclr.cc yet | [iclr.cc call for workshops](https://iclr.cc/Conferences/2027/CallForWorkshops), [dates](https://iclr.cc/Conferences/2027/Dates) |
| SEA @ ICLR 2027 (Scaling Environments for Agents) | Short (4 pp) or long (9 pp); benchmark construction is in scope | Feb 1, 2027 (marked tentative) | Call posted; the template and submission link were still "will be posted here" (checked 2026-12-15) | [sea-workshop.github.io/2027](https://sea-workshop.github.io/2027/) |
| Efficient Reasoning @ ICLR 2027 | Workshop | Unknown: the page did not load | Check | [workshop page](https://ddigimon.github.io/workshop/efficient-reasoning-iclr-2027/) |
| ACL 2027 (Kyoto, Aug 17–22, 2027) | Main via ARR; no resource or benchmark track | ARR Jan 4, 2027 | Posted | [ACL 2027 first call](https://www.aclweb.org/portal/content/acl-2027-first-call-papers) |
| ICML 2027 workshops (Aug 5–6, 2027) | Workshop papers | Not announced (checked 2026-12-14) | | [icml.cc dates](https://icml.cc/Conferences/2027/Dates) |
| NeurIPS 2027 | Evaluations & Datasets track | Not announced (checked 2026-12-14); only "2027 -- Europe" is listed. For reference only, the 2026 track's deadline was early May 2026 | | [neurips.cc future meetings](https://neurips.cc/Conferences/FutureMeetings) |
| COLM 2027 | Main | Not announced (checked 2026-12-14); colm.cc still shows 2026 | | [colm.cc](https://colm.cc/) |
| MLSys 2027 | Main | Oct 30, 2026: **passed** | | [mlsys.org](https://mlsys.org) |
| ICLR 2027 main | Main | Sep 25, 2026: **passed** | | [iclr.cc dates](https://iclr.cc/Conferences/2027/Dates) |

Realistic order: an ICLR 2027 agent workshop such as SEA (Feb 1) with results from the first run, then ICML 2027 as a benchmarks contribution (Jan 22) only if the run finishes by mid-January, otherwise the NeurIPS 2027 Evaluations & Datasets track once its dates are posted.

## 5. Name check and rename

The project was first called TriadBench. On 2026-12-14 Pavankalyan chose to rename it **CtxFrontier** everywhere (repository, package, CLI, workflows, tests, README, paper and post). This section keeps the check that led to it.

| where | "TriadBench" (old name) | close matches |
|---|---|---|
| GitHub (repository search) | 0 results for `triadbench` | `triad-bench` returns 4, including the repository nanaoto/TRIAD-Bench (1 star, no description, not readable from here) and two unrelated triad benchmarks. Code search finds only STREAM "triad" CPU kernels. |
| arXiv and web | No exact match | **TRIAD: Benchmarking Omni-Modal Ambiguity in Multimodal Large Language Models** ([arXiv 2610.30841](https://arxiv.org/abs/2610.30841)), a NeurIPS 2026 poster; also TRIAD: Multimodal Retrieval across Abstraction, Constraints, and State (2611.12364), Tri-Bench (2512.08860), TriBench and TrioBench. |
| Papers with Code | Could not check | The site did not respond to fetches. A secondary source ([codesota.com](https://codesota.com/papers-with-code/shutdown)) reports Meta shut it down in July 2025 and pointed users to Hugging Face. |

The old name was not literally taken, but an accepted NeurIPS 2026 benchmark called TRIAD and a repository called TRIAD-Bench would have shared search results with it. Three alternatives had 0 GitHub repositories and no exact match on the web or arXiv (checked 2026-12-14): **CtxFrontier** (chosen), ParetoCtx and ContextYCSB. ContextBench and context-bench are taken (arXiv 2602.05892 and two GitHub projects).

One caution: DolphinBench's title also uses "frontier", so search results for "agent context frontier" will show it next to CtxFrontier. The name check above was a search on that date, not a trademark search.
