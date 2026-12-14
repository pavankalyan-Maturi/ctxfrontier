"""Exact-count preflight, 95K refusal, $-capped chunks, and settle-before-cap (mock only)."""
import json
from pathlib import Path

import pytest

import ctxfrontier.runner as runner_mod
from ctxfrontier.batches import BatchRegistry
from ctxfrontier.runner import RunConfig, Runner, build_episodes

CFG = Path(__file__).resolve().parents[1] / "configs" / "smoke_mock.toml"


def _runner(tmp_path, scale=1.0, **kw):
    cfg = RunConfig.load(CFG, out_dir=str(tmp_path / "res"), cache_dir=str(tmp_path / "cache"), **kw)
    r = Runner(cfg)
    r.backend.token_scale = scale            # real tokenizer denser than chars/3
    return cfg, r


def test_every_sent_request_was_counted_first(tmp_path):
    cfg, r = _runner(tmp_path)
    r.run(build_episodes(cfg))
    assert r.backend.counts >= r.backend.calls > 0


def test_prompts_over_the_actual_token_cap_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "MAX_ACTUAL_TOKENS", 2_000)
    cfg, r = _runner(tmp_path, scale=2.0)
    outs = r.run(build_episodes(cfg))
    refused = [o for o in outs if o.error == "prompt_over_95k"]
    assert refused and all(n > 2_000 for n in r.refused.values())
    calls = [json.loads(l) for l in (tmp_path / "res" / "smoke_mock" / "calls.jsonl").read_text().splitlines()]
    assert all(c["usage"]["input_tokens"] + c["usage"]["cache_creation_input_tokens"]
               + c["usage"]["cache_read_input_tokens"] <= 2_000 for c in calls)


def test_submissions_are_split_into_capped_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "CHUNK_USD", 0.0005)
    cfg, r = _runner(tmp_path)
    r.run(build_episodes(cfg))
    reg = BatchRegistry(tmp_path / "cache" / "batches-mock.jsonl")
    assert len(reg.submitted) > 3
    assert all(reg.is_settled(b) for b in reg.submitted)


def test_spend_never_exceeds_stop_even_when_tokens_are_3x_the_estimate(tmp_path, monkeypatch):
    # The incident: real tokens far above chars/3. With exact counts the reservation
    # bounds the actual cost, so the stop holds and nothing is lost.
    monkeypatch.setattr(runner_mod, "CHUNK_USD", 0.0005)
    stop = 0.002
    cfg, r = _runner(tmp_path, scale=3.0, stop_at=stop)
    outs = r.run(build_episodes(cfg))
    assert r.stopped and r.tracker.spent <= stop
    answered = [o for o in outs if o.error is None]
    assert answered, "results of chunks that fit must be kept, not thrown away"
    assert all(o.error in (None, "budget_stop") for o in outs)


def test_chunk_refused_when_it_costs_more_than_what_is_left(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "CHUNK_USD", 10.0)              # one big chunk
    cfg, r = _runner(tmp_path, stop_at=0.0001)
    outs = r.run(build_episodes(cfg))
    assert r.stopped and r.backend.calls == 0 and r.tracker.spent == 0
    assert all(o.error == "budget_stop" for o in outs)


def test_batch_marked_settled_before_the_hard_cap_can_fire(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_mod, "exact_cost", lambda *a, **k: 0.0)   # simulate a bad reservation
    cfg, r = _runner(tmp_path, scale=3.0, stop_at=0.0001, hard_cap=0.0001)
    r.run(build_episodes(cfg))
    assert r.stopped and "HARD CAP" in r.stopped
    reg = BatchRegistry(tmp_path / "cache" / "batches-mock.jsonl")
    assert reg.submitted and all(reg.is_settled(b) for b in reg.submitted)
    led = (tmp_path / "cache" / "ledger-mock.jsonl").read_text()
    assert all(b in led for b in reg.submitted)                          # ledger has every batch


def test_plan_prices_only_unfinished_work(tmp_path):
    from ctxfrontier import cli
    cfg, r = _runner(tmp_path)
    eps = build_episodes(cfg)
    r.run(eps[: len(eps) // 2])
    out = tmp_path / "plan.json"
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.main(["plan", str(CFG), "--cache", str(tmp_path / "cache"), "--count-tokens"])
    info = json.loads(buf.getvalue())
    assert info["already_finished"] >= 1 and info["episodes"] == len(eps)
    assert info["token_counts"]["counted"] >= 1
