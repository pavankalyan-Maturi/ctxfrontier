import pytest

from ctxfrontier.backends.mock import MockBackend
from ctxfrontier.formats import execute_dsl
from ctxfrontier.strategies import REGISTRY, supports
from ctxfrontier.workloads import WORKLOADS, make_workload

SIZES = {"w1_tabular": 50, "w2_support": 20, "w3_multihop": 50, "w4_agent": 10, "w5_handoff": 6}


@pytest.mark.parametrize("name", list(WORKLOADS))
def test_workloads_are_deterministic(name):
    w = make_workload(name)
    a = [(i.item_id, i.question, str(i.gold)) for i in w.items("dev", SIZES[name], 4)]
    b = [(i.item_id, i.question, str(i.gold)) for i in w.items("dev", SIZES[name], 4)]
    assert a == b and len(a) >= 4


def test_splits_differ():
    w = make_workload("w3_multihop")
    assert w.items("dev", 50, 2)[0].question != w.items("test", 50, 2)[0].question


def test_w1_gold_matches_dsl():
    for it in make_workload("w1_tabular").items("dev", 200, 10):
        rows = [u.meta for u in it.context["units"]]
        import json
        dsl = json.loads(it.oracle["dsl"]["emit"][len("QUERY: "):])
        assert execute_dsl(rows, dsl) == it.gold


@pytest.mark.parametrize("wl", list(WORKLOADS))
@pytest.mark.parametrize("strategy", sorted(REGISTRY))
def test_every_strategy_runs_every_supported_workload(wl, strategy):
    if not supports(strategy, wl):
        pytest.skip("not applicable")
    w, m = make_workload(wl), MockBackend()
    item = w.items("dev", SIZES[wl], 2)[0]
    gen = w.episode(item, strategy)
    n = 0
    try:
        req = next(gen)
        while True:
            assert req.messages and isinstance(req.system, str)
            assert "oracle" not in req.prompt_text()  # hints never leak into the prompt
            n += 1
            req = gen.send(m.complete(req, "mock-model", {}))
    except StopIteration as s:
        assert isinstance(s.value, str)
    assert n >= 1


def test_w1_distinct_items_send_distinct_prompts():
    from ctxfrontier.workloads import make_workload
    wl = make_workload("w1_tabular")
    plain = wl.items("test", 200, 40, kinds=["count", "sum", "argmax"])
    assert len({i.question for i in plain}) < len(plain)          # default can repeat (kept for old runs)
    dist = wl.items("test", 200, 40, kinds=["count", "sum", "argmax"], distinct=True)
    assert len({i.question for i in dist}) == len(dist) > 0
    ids = wl.items("test", 200, 30, kinds=["ids"], output_modes=["ids", "prose"], distinct=True)
    qs = [i.question for i in ids if i.params["output_mode"] == "ids"]
    assert len(set(qs)) == len(qs)
