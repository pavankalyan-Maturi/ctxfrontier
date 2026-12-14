import json
from pathlib import Path

from ctxfrontier.report import build_report
from ctxfrontier.runner import RunConfig, Runner, build_episodes, trim_to_budget

CFG = Path(__file__).resolve().parents[1] / "configs" / "smoke_mock.toml"


def _cfg(tmp_path, **kw):
    return RunConfig.load(CFG, out_dir=str(tmp_path / "res"), cache_dir=str(tmp_path / "cache"), **kw)


def test_end_to_end_mock_run_and_report(tmp_path):
    cfg = _cfg(tmp_path)
    eps, info = trim_to_budget(cfg, build_episodes(cfg), 4.5)
    assert info["est_usd"] > 0
    outs = Runner(cfg).run(eps)
    assert outs and all(o.error is None for o in outs)
    run_dir = tmp_path / "res" / "smoke_mock"
    calls = [json.loads(l) for l in (run_dir / "calls.jsonl").read_text().splitlines()]
    assert calls and all(c["usage"]["input_tokens"] >= 0 for c in calls)
    assert any(c["batch"] for c in calls) and any(not c["batch"] for c in calls)
    rep = build_report([run_dir], tmp_path / "rep").read_text()
    assert "MOCK BACKEND" in rep and "H1" in rep and "Leaderboard" in rep


def test_second_run_is_served_from_cache_at_zero_cost(tmp_path):
    cfg = _cfg(tmp_path)
    eps, _ = trim_to_budget(cfg, build_episodes(cfg), 4.5)
    r1 = Runner(cfg)
    r1.run(eps)
    spent = r1.tracker.spent
    cfg2 = _cfg(tmp_path)
    eps2, _ = trim_to_budget(cfg2, build_episodes(cfg2), 4.5)
    r2 = Runner(cfg2)
    r2.run(eps2)
    assert r2.tracker.spent == spent          # nothing new was billed


def test_budget_stop_marks_episodes_and_spends_nothing(tmp_path):
    cfg = _cfg(tmp_path, stop_at=0.000001)
    eps = build_episodes(cfg)
    r = Runner(cfg)
    outs = r.run(eps)
    assert r.stopped and r.tracker.spent == 0
    assert all(o.error == "budget_stop" for o in outs)


def test_trim_respects_budget(tmp_path):
    cfg = _cfg(tmp_path)
    eps = build_episodes(cfg)
    kept, info = trim_to_budget(cfg, eps, 0.001)
    assert info["upper_usd"] <= 0.001 and len(kept) < len(eps)


def test_latency_mode_records_ttft(tmp_path):
    cfg = _cfg(tmp_path, mode="latency")
    eps = [e for e in build_episodes(cfg) if e.item.workload == "w3_multihop"][:4]
    outs = Runner(cfg).run(eps)
    assert all(o.ttft_s and o.latency_s and o.ttft_s <= o.latency_s for o in outs)
