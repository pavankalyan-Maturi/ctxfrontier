# Workloads

All workloads are synthetic, generated from fixed seeds (`dev` seed 1000, `test` seed 2000), so they cannot appear in any model's training data in this exact form and anyone can regenerate them byte-for-byte. Each item has a gold answer and a scorer.

Scoring (all workloads): numeric answers match within 0.011; otherwise exact match after normalisation (case, `$`, commas, quotes); otherwise the gold string must appear in an answer no longer than max(3 × gold, gold + 40 characters), so a verbose answer cannot win by listing everything. W1 list answers are scored by set equality of order IDs.

## W1 Tabular QA

An orders table (order ID, customer, city, product, category, quantity, unit price, total, status, date) with 50 to 2,000 rows. Questions cycle through lookup, count, sum, argmax (customer with the largest total) and "list the order IDs where…". Gold answers are computed by the same query DSL the `schema` strategy uses, and a test checks they agree. Output modes: `ids` (return IDs) and `prose` (restate each matching row), to measure output-side cost.

## W2 Support chat

A customer-support conversation of 20 to 150 turns. Five facts (order ID, shipping address, plan, phone, device) are stated on customer turns in the first third; some are updated later (40–85% of the way through). The question asks for the current value, so a strategy that keeps the old value is wrong. Latency target: TTFT ≤ 1.5 s (SLO hit rate is reported).

## W3 Multi-hop documents

Short documents linking person → company → city → river, mixed with distractor documents (50 to 600 documents in total). Questions alternate 2-hop and 3-hop. Retrieval by the question's words finds the first hop but not the later ones.

## W4 Tool-using agent

An inventory agent's trace of 10 to 100 steps calling `get_stock`, `move_stock` and `get_price` on six SKUs. Tool results are JSON and carry structured slots. The probe asks for a field (stock, warehouse or price) whose value was changed by a later call.

## W5 Multi-agent handoff

Three agents in sequence: intake (account ID, refund amount, callback time), diagnosis (error code, firmware, root cause) and resolution. Each agent sees 6 to 60 turns of its own, then hands off to the next using the strategy's `handoff()`. The final agent is asked for a fact from the first or second stage.

## W6 Coding agent (future work)

Planned: repository-level edit tasks where the context is source files and test output, scored by running tests. Not built, because a fair version needs a sandbox and a much larger budget than this release's $5 cap.
