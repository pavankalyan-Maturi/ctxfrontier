"""Free paths: replay from cache, token audit, and the report on an all-error run."""
from pathlib import Path

from ctxfrontier import cli
from ctxfrontier.report import build_report
from ctxfrontier.runner import RunConfig, Runner, build_episodes

CFG = Path(__file__).resolve().parents[1] / "configs" / "smoke_mock.toml"


def _cfg(tmp_path, **kw):
    return RunConfig.load(CFG, out_dir=str(tmp_path / "res"), cache_dir=str(tmp_path / "cache"), **kw)


def test_replay_serves_cache_only_and_marks_the_rest_not_run(tmp_path):
    cfg = _cfg(tmp_path)
    eps = build_episodes(cfg)
    Runner(cfg).run(eps[: len(eps) // 2])                       # cache half the episodes
    rcfg = _cfg(tmp_path, backend="replay", name="replayed")
    r = Runner(rcfg)
    outs = r.run(build_episodes(rcfg))
    assert r.tracker.spent == 0
    assert any(o.error is None for o in outs) and any(o.error == "not_run" for o in outs)
    assert not (tmp_path / "cache" / "ledger-replay.jsonl").exists()


def test_report_survives_a_run_with_no_answers(tmp_path):
    cfg = _cfg(tmp_path, stop_at=0.000001)
    r = Runner(cfg)
    r.run(build_episodes(cfg))                                  # every episode budget_stop, 0 tokens
    build_report([tmp_path / "res" / "smoke_mock"], tmp_path / "rep")   # used to raise on log scale
    assert (tmp_path / "rep" / "report.md").exists()


def test_token_audit_reads_cache_only(tmp_path, capsys):
    cfg = _cfg(tmp_path)
    Runner(cfg).run(build_episodes(cfg))
    assert cli.main(["token-audit", str(CFG), "--cache", str(tmp_path / "cache")]) == 0
    out = capsys.readouterr().out
    assert "Token audit" in out and "| csv |" in out
