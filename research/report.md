# Context representation for LLM agents: what is known, what is not

*Phase 1 research report for CtxFrontier. Checked 2026-12-14. Every citation below was opened at its primary source (arXiv abstract, venue page or official docs) and is listed with its identifier in the three source files beside this report: `prior_art_matrix.md`, `techniques_A.md` and `techniques_B_theory.md`. Quotes are from those sources. Claims are tagged:*

- **[established]**: several independent primary sources agree, or it is a theorem.
- **[emerging]**: one or two recent primary sources, not yet replicated.
- **[speculative]**: our own reasoning or an untested analogy.

## 1. The problem in one paragraph

An agent's context is a working set that gets rebuilt on every call. What goes into it, in what form and in what order sets three things at once: how many tokens are billed and held in the KV cache (size), how long the user waits (latency, split into prefill to the first token and decode after it), and whether the answer is right (quality). Most published work optimises one of the three and reports the others loosely, on its own workload. The open practical question is which *representation* of the same information (raw rows vs a schema card, a transcript vs typed state, a summary vs an index the model can follow) sits on the frontier of all three for a given kind of agent work.

## 2. Theory

**Rate–distortion is the right frame, with two extra axes.** Shannon's rate–distortion theory gives the minimum rate needed to represent a source within a stated average distortion (Shannon 1959) **[established]**. Context compression is a rate–distortion problem where rate is tokens and distortion is task error. Two departures matter. First, the "decoder" is the LLM reading the compressed text as-is; there is no matched decoder, so classical bounds do not transfer directly **[speculative]**. Second, real systems add a compute axis: power–rate–distortion analysis extends R-D "by including another dimension, the power consumption" (He et al. 2005) **[established]**, and for agents the analogous third axis is latency. A 2026 survey frames KV-cache eviction, prompt pruning, bounded architectural state and agent memory consolidation as one rate–distortion compaction problem and reports that repeated agent compaction "is almost never measured" (Colaco & Lahjouji, arXiv:2607.08032; abstract only read) **[emerging]**.

**Prediction is compression.** Predictive models and lossless compressors are equivalent; Chinchilla 70B "compresses ImageNet patches to 43.4% and LibriSpeech samples to 16.4% of their raw size" (Delétang et al., arXiv:2309.10668) **[established]**. Compression ability tracks benchmark ability roughly linearly across models (Huang et al., arXiv:2404.09937) **[emerging]**. Implication for agents: the model is itself a strong prior, so the context should carry what the model cannot predict (task-specific state, IDs, numbers), not what it can (boilerplate) **[speculative]**.

**Thinking and output tokens are compute, not just cost.** Chain of thought strictly increases what a transformer can compute (Merrill & Sabharwal, arXiv:2310.07923; Li et al., arXiv:2402.12875; Feng et al., arXiv:2305.15408) **[established]**, and test-time compute can substitute for model size on problems where the small model has non-trivial success (Snell et al., arXiv:2408.03314) **[established]**. So cutting output tokens is safe for restating known content (IDs instead of rows) but not for reasoning steps **[speculative]**.

**Latency is asymmetric.** Inference has "a compute-intensive prompt computation, and a memory-intensive token generation" (Splitwise, arXiv:2311.18677); DistServe defines TTFT for prefill and time per output token for decode and shows interference between them (arXiv:2401.09670) **[established]**. Microsoft's Azure OpenAI guide: "each prompt token adds little time compared to each incremental token generated" and output tokens are "the primary driver" of total time **[established, vendor doc]**. Anthropic's latency guide is qualitative only ("The fewer tokens the model has to process and generate, the faster the response will be"). Consequence: a representation that halves output tokens can beat one that halves input tokens on end-to-end latency **[speculative until measured; H5 tests it]**.

## 3. Master table: techniques by the constraint they attack

Cost and analogy columns are our analysis unless the source says so.

| technique (source) | constraint optimised | cost paid | maturity | closest CS analogy | where the analogy breaks |
|---|---|---|---|---|---|
| LLMLingua (2310.05736) | input tokens, TTFT | lossy; a small LM must run first | OSS tool | perceptual lossy coding | no decoder: the target LLM reads the lossy text as-is |
| LongLLMLingua (2310.06839) | input tokens; lost-in-middle | query-dependent, so output cannot be cached across questions | OSS tool | predicate push-down | a DB predicate is exact; this drops text by a learned score |
| LLMLingua-2 (2403.12968) | input tokens, compressor latency | trained classifier; lossy | OSS tool | learned keep/drop filter | probabilistic, not exact on any predicate |
| Selective Context (2310.06201) | input tokens, KV | lossy | research | entropy coding | an entropy coder keeps everything; this deletes |
| Gist tokens (2304.08467), ICAE (2307.06945), xRAG (2405.13792), 500xCompressor (2408.03094) | input tokens | model training; opaque; task-dependent loss | research | materialized view / learned codec | not inspectable or exact; needs weight access |
| Cartridges (2506.06266) | KV memory, throughput | offline training per corpus | research | precompiled index | not incrementally refreshable, not exact |
| RAPTOR (2401.18059) | multi-step / whole-document quality | LLM summarisation at index time | research / OSS | B-tree with summaries in inner nodes | inner nodes are lossy LLM summaries, not exact keys |
| GraphRAG (2404.16130), LightRAG (2410.05779) | global "sensemaking" quality | expensive LLM extraction at index time | OSS tool | OLAP aggregates / graph index | aggregates are LLM-written; deletes are hard |
| HippoRAG (2405.14831), HippoRAG 2 (2502.14802) | multi-hop quality | entity extraction | research / OSS | graph index + PageRank | runs over a noisy, extracted graph |
| ColBERT (2004.12832), ColBERTv2 (2112.01488) | retrieval quality vs latency | index memory | OSS tool | inverted index | "terms" are contextual vectors; residuals are lossy |
| HNSW (1603.09320), PQ (TPAMI 2011), DiskANN (NeurIPS 2019) | retrieval latency, index memory | approximate recall | production | skip list / vector quantisation / disk B-tree | greedy high-dimensional search; approximate distances |
| MemGPT (2310.08560) | fixed window size | extra calls; LLM decides what to page | research → product | OS virtual memory | the page-replacement policy is the LLM's judgement; pages are lossy |
| Mem0 (2504.19413), A-MEM (2502.12110) | long-term memory size | extraction calls; lossy | product / research | key-value store with consolidation | keys and merges are LLM-decided |
| ACON (2510.00615) | peak context in long-horizon agents | optimisation loop + distilled compressor | research | tuned lossy codec | no formal distortion measure |
| Sleep-time compute (2504.13171) | test-time latency and compute | offline compute wasted if queries are unpredictable | research | materialized views / prefetch | precomputed text is not an exact result |
| Multi-agent context isolation (Anthropic, 2025 blog) | breadth per context window | about 15× chat tokens | production | fork-join / map-reduce | workers return lossy summaries |
| PagedAttention / vLLM (2309.06180) | KV fragmentation → throughput | none for quality | production | paging + copy-on-write | no MMU or page faults |
| RadixAttention / SGLang (2312.07104) | TTFT via prefix KV reuse | memory for cached prefixes | production | radix tree + LRU | values depend on the whole prefix |
| Prompt caching (Anthropic, OpenAI docs) | input cost, TTFT | write premium; TTL; exact-prefix discipline | production | prefix-keyed memo cache with TTL | any byte change before the breakpoint invalidates everything after it |
| CacheBlend (2405.16444) | TTFT for non-prefix reuse | partial recompute | OSS tool | memoisation with partial invalidation | reused chunks are slightly stale |
| H2O (2306.14048), StreamingLLM (2309.17453), SnapKV (2404.14469), PyramidKV (2406.02069) | KV memory | evicted tokens cannot be recovered | research → production-adjacent | cache eviction (LFU, ring buffer) | no backing store; "pinned" tokens are an attention artefact |
| GQA (2305.13245), MLA (2405.04434), KIVI (2402.02750), KVQuant (2401.18079) | KV memory | training change or quantisation loss | production | dedup / low-rank / scalar quantisation | lossy; outlier channels matter |
| Mamba (2312.00752), Mamba-2 (2405.21060), RWKV (2305.13048), Jamba (2403.19887), Titans (2501.00663) | state size independent of length | fixed-size state forgets | research → production (Jamba) | bounded buffer / streaming sketch | what is kept is learned, not specified |
| NSA (2502.11089), MoBA (2502.13189), DeepSeek-V3.2 sparse attention (2512.02556) | attention compute at long length | training; selection errors | production (V3.2) | index-guided scan | selection is learned |
| Speculative decoding (2211.17192, 2302.01318), Medusa (2401.10774), EAGLE 1–3 (2401.15077, 2406.16858, 2503.01840) | decode latency | draft compute; no quality loss under exact verification | production | speculative execution | the draft predicts tokens or features, verified exactly |
| XGrammar (2411.15100), Outlines (2307.09702) | output validity; low overhead | grammar engineering | production | pushdown automaton / FSM | masks a distribution over subword tokens |
| Diff edit formats (Aider docs; Diff-XYZ 2510.12487; 2604.27296) | output tokens → decode latency | format errors; patches may not apply | production / research | delta encoding | an LLM-written diff can fail to apply |
| Skeleton-of-Thought (2307.15337) | end-to-end decode latency | parallel calls; consistency | research | fork-join | points are not independent |

## 4. Evidence

**Longer context degrades quality, unevenly.** [established] Performance "significantly degrades when models must access relevant information in the middle of long contexts" (Lost in the Middle, 2307.03172). Across 18 models, "performance grows increasingly unreliable as input length grows" (Chroma, Context Rot, 2025). Without literal word overlap, "at 32K ... 11 models drop below 50% of their strong short-length baselines" (NoLiMa, 2502.05167). Irrelevant text alone hurts: "model performance is dramatically decreased when irrelevant information is included" (Shi et al., 2302.00093).

**Multi-turn is its own failure mode.** [established for chat, emerging for agents] Top LLMs show "an average drop of 39%" from single-turn to multi-turn across six generation tasks, mostly from unreliability (Laban et al., 2505.06120). Whether compaction or typed state recovers this in agent traces is the open part (H3).

**Retrieval vs long context is a trade, not a winner.** [established] "When resourced sufficiently, LC consistently outperforms RAG ... However, RAG's significantly lower cost remains a distinct advantage" (Li et al., 2407.16833). Quality vs number of retrieved chunks is "an inverted U-shaped curve" (Yu et al., 2409.01666), and more passages eventually hurt because of hard negatives (Jin et al., 2410.05983). Retrieval helps even models with long windows (Xu et al., 2310.03025).

**Cheap context management can match expensive context management.** [emerging] For software-engineering agents, simple observation masking matches LLM summarisation at about half the cost (The Complexity Trap, 2508.21433; see also 2606.10209). ACON reports 26–54% lower peak tokens with better task success (2510.00615).

**Representation format matters for tables.** [established that it matters, emerging on direction] Serialisation format changes table-QA accuracy (Table Meets LLM, 2305.13062; Singha et al., 2310.10358); prompt formatting alone can swing results by up to 40% (2411.10541). Routing large tables to code or a query engine instead of raw rows cuts tokens sharply (Datalake Agent, 2510.14808, up to 87% fewer tokens; TableRouter, 2611.32006). The size at which schema-plus-code overtakes raw rows has not been measured across formats on one model (H1, H2).

**Handoffs between agents.** [emerging] Structured handoff protocols are proposed (PACT, 2606.05304; Routed Graph Handoff, 2608.25277), and a preregistered study found no single-agent setup that always dominated (2612.04274). Typed vs summary handoffs at equal tokens is open (H4).

**Caching is the largest free win, when the layout allows it.** [established for cost, emerging for agents] Agent-workload measurements report cost reductions of 41–80% and TTFT reductions of 13–31% from cache-aware layout (Don't Break the Cache, 2601.06007). Query-dependent compression breaks prefix caching by construction (follows from LongLLMLingua's design; H6 measures the trade).

**Output tokens dominate latency.** [established at the serving level, see §2] What is missing is agent-level measurement of output-side representations (IDs, diffs, skeletons) against input-side ones on the same tasks (H5).

## 5. Existing benchmarks and the gap

The broad claim "nobody measures size, latency and quality together" is false. Close neighbours: Beyond Token Savings (2609.32961), BudgetBench (2609.13149, which already has a swappable strategy contract), CTXAgent (2610.34425), AgentMemBench (2608.00009), Mem0's LoCoMo evaluation (2504.19413) and its follow-up (2601.07978), and Don't Break the Cache (2601.06007). See `prior_art_matrix.md` for 66 related works.

**The defensible gap** is narrower: one open protocol, across five structurally different agent workloads (tables, chat, multi-hop documents, tool traces, multi-agent handoffs), where the variable under test is the *representation* (format, schema plus code, index plus fetch, cache layout, typed slots, output IDs), with TTFT and decode reported separately and a Pareto frontier per workload. The strategy interface itself is not new (BudgetBench has one); the workload spread and the representation-first framing are.

## 6. Open problems

1. **Compaction compounding.** Repeated summarisation over long horizons loses information per fold; the loss curve per fold is rarely measured (Colaco & Lahjouji note this). [emerging]
2. **Caching vs query-aware compression.** No published frontier shows where query-aware compression's accuracy gain outweighs losing the prefix cache. [open; H6]
3. **Output-side representations.** IDs, diffs and skeletons are known to cut decode time; their accuracy cost on agent tasks is not mapped. [open; H5]
4. **Typed state vs free-text memory.** Production memory systems store LLM-extracted text; whether typed slots with newest-wins semantics are both smaller and more accurate on superseded facts is untested at scale. [open; H3, H4]
5. **Latency measurement on shared infrastructure.** Hosted runners and shared APIs make TTFT noisy; benchmarks rarely report within-batch comparability. [methodological]
6. **Analogies that mislead.** Many techniques borrow DB/OS names (paging, materialized views, indexes) but are lossy and model-judged; benchmarks should measure the loss rather than assume the analogy holds. [speculative]

## 7. What we did not cite

Two items could not be verified at a primary source and are excluded: a widely repeated vendor line about output-token latency share, and the Kaminsky/Grois complexity–rate–distortion papers (see "Unverified / unreachable" in `techniques_B_theory.md`).
