1. Hand the folder `context_bench/repo/` (or `ctxfrontier.zip`) to Claude Code and ask it to create a private GitHub repo and push it.
2. Add the repository secret `BENCH_ANTHROPIC_KEY` (Settings → Secrets and variables → Actions), then run the `smoke` workflow.
3. Run `benchmark` with `dry_run=true`, then `main_haiku`, `latency_haiku` and `check_sonnet` in that order (≈ $2.80, worst case $4.00, hard stop $4.50; H2 and H5 are the headline hypotheses, see paper/positioning.md).
4. Download the `report` artifact and paste `leaderboard.md` and the hypotheses table into the README, the paper's Section 7 and the launch post.
5. Check the name "CtxFrontier" for collisions, then make the repo public and post the paper to arXiv.
