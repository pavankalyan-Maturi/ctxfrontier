"""Ledger durability, fail-closed guard, batch-ID persistence and no-resubmit."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from ctxfrontier import cli
from ctxfrontier.batches import BatchPending, BatchRegistry
from ctxfrontier.budget import CostTracker, LedgerWriteError
from ctxfrontier.pricing import PRICES, cost_usd
from ctxfrontier.runner import RunConfig, Runner, build_episodes
from ctxfrontier.types import Request, Usage

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs" / "smoke_mock.toml"


# --------------------------------------------------------------------------- write failure
def test_settle_raises_and_still_counts_when_ledger_unwritable(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    t = CostTracker(4.5, 5.0, ledger=blocker / "ledger.jsonl")      # parent is a file -> OSError
    t.reserve(0.1)
    with pytest.raises(LedgerWriteError, match="UNRECORDED SPEND"):
        t.settle(0.1, 0.05, "p")
    assert t.spent == pytest.approx(0.05)


@pytest.mark.parametrize("mode", ["quality", "latency"])
def test_run_aborts_after_first_paid_round_if_ledger_write_fails(tmp_path, mode):
    cfg = RunConfig.load(CFG, out_dir=str(tmp_path / "res"), cache_dir=str(tmp_path / "cache"), mode=mode)
    eps = build_episodes(cfg)
    r = Runner(cfg)
    (tmp_path / "cache" / "ledger-mock.jsonl").mkdir()               # a directory: append fails
    with pytest.raises(LedgerWriteError):
        r.run(eps)
    first_round = len(eps) if mode == "quality" else 1
    assert 0 < r.backend.calls <= first_round                        # nothing sent after the failure


# --------------------------------------------------------------------------- fail-closed guard
def _guard(tmp_path, prior=""):
    return cli.main(["ledger-guard", "--cache", str(tmp_path), "--prior-spend", prior])


def test_guard_refuses_on_cache_miss_without_prior_spend(tmp_path, capsys):
    assert _guard(tmp_path) == 1
    assert "Refusing paid calls" in capsys.readouterr().out
    assert not (tmp_path / "ledger-anthropic.jsonl").exists()


def test_guard_seeds_prior_spend_on_cache_miss(tmp_path):
    assert _guard(tmp_path, "0.42") == 0
    assert CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl").spent == pytest.approx(0.42)


def test_guard_ignores_prior_spend_when_ledger_exists(tmp_path):
    led = tmp_path / "ledger-anthropic.jsonl"
    led.write_text(json.dumps({"phase": "smoke", "cost": 0.01, "note": ""}) + "\n")
    assert _guard(tmp_path, "1.0") == 0
    assert CostTracker(4.5, 5.0, led).spent == pytest.approx(0.01)   # no double count


# --------------------------------------------------------------------------- batches
class FakeBatches:
    def __init__(self, status="ended"):
        self.status, self.created, self.n = status, [], 0

    def create(self, requests):
        self.n += 1
        bid = f"msgbatch_fake{self.n}"
        self.created.append((bid, [r["custom_id"] for r in requests]))
        return SimpleNamespace(id=bid)

    def retrieve(self, bid):
        return SimpleNamespace(processing_status=self.status, request_counts=SimpleNamespace(processing=1))

    def results(self, bid):
        ids = dict(self.created)[bid]
        msg = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], stop_reason="end_turn",
                              usage=SimpleNamespace(input_tokens=1000, output_tokens=100,
                                                    cache_creation_input_tokens=0, cache_read_input_tokens=0))
        return [SimpleNamespace(custom_id=c, result=SimpleNamespace(type="succeeded", message=msg)) for c in ids]


def _backend(fake):
    from ctxfrontier.backends.anthropic_backend import AnthropicBackend
    be = AnthropicBackend.__new__(AnthropicBackend)
    be.client = SimpleNamespace(messages=SimpleNamespace(batches=fake))
    be.poll_s = 0.0
    return be


def _reqs(n=3):
    rs = [Request(system="s", messages=[{"role": "user", "content": f"q{i}"}], max_tokens=50) for i in range(n)]
    return {r.cache_key("claude-haiku-5-5", {}, 0, "quality"): r for r in rs}


def test_batch_id_persisted_before_waiting_and_never_resubmitted(tmp_path):
    tr = CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl")
    reg = BatchRegistry(tmp_path / "batches-anthropic.jsonl", tracker=tr)
    fake = FakeBatches(status="in_progress")
    reqs = _reqs()
    with pytest.raises(BatchPending) as ei:                           # job "dies" while the batch runs
        _backend(fake).batch(reqs, "claude-haiku-5-5", {}, registry=reg, phase="t",
                             deadline=time.monotonic() - 1)
    bid = ei.value.batch_id
    # ID is on disk in the registry AND the ledger, before any result arrived
    reg2 = BatchRegistry(tmp_path / "batches-anthropic.jsonl")
    assert reg2.get(bid)["keys"] == list(reqs)
    assert bid in (tmp_path / "ledger-anthropic.jsonl").read_text()
    # a re-run (fresh objects, batch now ended) collects it instead of creating a new one
    fake.status = "ended"
    seen = []
    out = _backend(fake).batch(reqs, "claude-haiku-5-5", {}, registry=reg2, phase="t",
                               on_chunk=lambda b, k, r: seen.append(b))
    assert fake.n == 1 and seen == [bid] and set(out) == set(reqs)


def test_resume_never_submits_and_refuses_unknown_ids(tmp_path, monkeypatch):
    fake = FakeBatches()
    monkeypatch.setattr("ctxfrontier.backends.make_backend", lambda name, **kw: _backend(fake))
    assert cli.main(["resume-batches", "--ids", "msgbatch_unknown", "--cache", str(tmp_path)]) == 2
    tr = CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl")
    reg = BatchRegistry(tmp_path / "batches-anthropic.jsonl", tracker=tr)
    reqs = _reqs()
    bid = fake.create([{"custom_id": k} for k in reqs]).id
    reg.record_submitted(bid, "claude-haiku-5-5", "main_haiku:quality", list(reqs))
    fake.n = 0
    assert cli.main(["resume-batches", "--ids", bid, "--cache", str(tmp_path)]) == 0
    assert fake.n == 0                                                # nothing submitted
    spent1 = CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl").spent
    assert spent1 == pytest.approx(3 * cost_usd("claude-haiku-5-5", Usage(1000, 100), batch=True))
    assert cli.main(["resume-batches", "--ids", bid, "--cache", str(tmp_path)]) == 0   # idempotent
    assert CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl").spent == pytest.approx(spent1)


# --------------------------------------------------------------------------- pricing
def test_price_table_and_batch_discount():
    assert PRICES["claude-haiku-5-5"][:2] == (0.10, 0.50)
    assert PRICES["claude-sonnet-5-5"][:2] == (2.00, 10.00)
    u = Usage(input_tokens=10_000, output_tokens=2_000)
    for m in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        assert cost_usd(m, u, batch=True) == pytest.approx(0.5 * cost_usd(m, u))
    assert cost_usd("claude-sonnet-5-5", u) == pytest.approx(20 * cost_usd("claude-haiku-5-5", u))


# --------------------------------------------------------------------------- workflows
PAID = ["benchmark.yml", "smoke.yml", "resume_batches.yml"]


@pytest.mark.parametrize("name", PAID)
def test_paid_workflows_are_dispatch_only_with_unique_cache_keys(name):
    wf = (ROOT / ".github" / "workflows" / name).read_text()
    on = wf.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch" in on
    for trig in ("push", "pull_request", "schedule", "workflow_run"):
        assert f"\n  {trig}" not in on
    assert "pull_request_target" not in wf
    assert "key: ctxfrontier-${{ github.run_id }}-${{ github.run_attempt }}" in wf
    assert "prior_spend_usd" in wf and "ledger-guard" in wf and "ledger-show" in wf
    assert "group: ctxfrontier-spend" in wf


def test_plan_workflow_is_count_only():
    wf = (ROOT / ".github" / "workflows" / "plan_exact.yml").read_text()
    on = wf.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch" in on and "\n  push" not in on and "pull_request" not in wf
    assert "ctxfrontier plan" in wf and "--count-tokens" in wf
    for paid in ("ctxfrontier run", "ctxfrontier -v run", "ctxfrontier smoke", "resume-batches"):
        assert paid not in wf


def test_count_only_backend_refuses_generation():
    from ctxfrontier.backends.anthropic_backend import AnthropicBackend
    be = AnthropicBackend.__new__(AnthropicBackend)
    be.count_only = True
    with pytest.raises(RuntimeError, match="count-only"):
        be.complete(Request(system="s", messages=[{"role": "user", "content": "x"}]), "claude-haiku-5-5", {})
    with pytest.raises(RuntimeError, match="count-only"):
        be.submit({}, "claude-haiku-5-5", {})


def test_mark_settled_reads_cost_from_ledger_and_leaves_ledger_unchanged(tmp_path):
    from ctxfrontier.batches import BatchRegistry
    from ctxfrontier.cli import main
    tr = CostTracker(4.5, 5.0, tmp_path / "ledger-anthropic.jsonl")
    reg = BatchRegistry(tmp_path / "batches-anthropic.jsonl", tr)
    reg.record_submitted("msgbatch_X", "m", "p", ["k"])
    tr.record("p", 0.42, "batch msgbatch_X: 1/1 ok")
    before = (tmp_path / "ledger-anthropic.jsonl").read_text()
    assert main(["mark-settled", "--cache", str(tmp_path), "--batch-id", "msgbatch_X", "--note", "n"]) == 0
    assert (tmp_path / "ledger-anthropic.jsonl").read_text() == before
    r = BatchRegistry(tmp_path / "batches-anthropic.jsonl")
    assert r.settled["msgbatch_X"] == pytest.approx(0.42)
    assert main(["mark-settled", "--cache", str(tmp_path), "--batch-id", "msgbatch_Y", "--note", "n"]) == 1


def test_stop_is_locked_at_ledger_total():
    from ctxfrontier.cli import AUTO_STOP, HARD_CAP
    assert AUTO_STOP == HARD_CAP == 6.900215
