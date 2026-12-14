"""Checks for the headline-hypothesis run design: per-cell repeats, W1 question kinds,
repeats averaged per item before CIs, and the CI-separation readout."""
from pathlib import Path

from ctxfrontier import hypotheses as H
from ctxfrontier.runner import RunConfig, build_episodes
from ctxfrontier.workloads import make_workload

ROOT = Path(__file__).resolve().parents[1]


def test_w1_kinds_filter():
    items = make_workload("w1_tabular").items("test", 50, 8, kinds=["ids"], output_modes=["ids", "prose"])
    assert len(items) == 16
    assert {i.params["qtype"] for i in items} == {"ids"}
    assert {i.params["output_mode"] for i in items} == {"ids", "prose"}


def test_cell_repeats_override():
    cfg = RunConfig.load(ROOT / "configs/main_haiku.toml")
    eps = build_episodes(cfg, {"w1_tabular"})
    big = [e for e in eps if e.item.params["size"] == 2000]
    # H2 headline: 400 distinct items, one repeat, sized for a ~10-point gap.
    assert {e.repeat for e in big} == {0}
    assert len({e.item.item_id for e in big}) == 400
    # A cell-level repeats value still overrides the run's repeats.
    import dataclasses
    h2 = next(c for c in cfg.cells if 2000 in c.sizes)
    cfg2 = dataclasses.replace(cfg, cells=[dataclasses.replace(h2, repeats=3, n=5)])
    eps2 = build_episodes(cfg2, {"w1_tabular"})
    assert {e.repeat for e in eps2} == {0, 1, 2}
    assert len({e.item.item_id for e in eps2}) == 5
    h5 = [e for e in eps if e.item.params["qtype"] == "ids"]
    assert {e.repeat for e in h5} == {0}
    assert len({e.item.item_id.rsplit("-", 1)[0] for e in h5}) == 160


def test_repeats_do_not_inflate_items():
    rec = lambda item, rep, c: {"item_id": item, "repeat": rep, "correct": c}
    a = [rec("i1", 0, 1), rec("i1", 1, 0), rec("i2", 0, 1), rec("i2", 1, 1)]
    b = [rec("i1", 0, 0), rec("i1", 1, 0), rec("i2", 0, 1), rec("i2", 1, 0)]
    x, y = H._paired(a, b)
    assert x == [0.5, 1.0] and y == [0.0, 0.5]


def test_separation_readout():
    assert "CIs separate" in H._separation([1.0] * 80, [0.0] * 80)
    assert "CIs overlap" in H._separation([1.0, 0.0] * 40, [0.0, 1.0] * 40)
    assert "CIs separate" in H._sep_stat("tok", [20.0] * 30, [300.0] * 30)
