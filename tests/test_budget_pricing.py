import pytest

from ctxfrontier.budget import BudgetExceeded, CostTracker
from ctxfrontier.pricing import cost_usd, upper_bound_cost
from ctxfrontier.types import Usage


def test_haiku_prices_and_batch_discount():
    u = Usage(input_tokens=100_000, output_tokens=100_000)        # at the 100K threshold: base rate
    assert cost_usd("claude-haiku-5-5", u) == pytest.approx(0.06)
    assert cost_usd("claude-haiku-5-5", u, batch=True) == pytest.approx(0.03)


def test_haiku_long_context_rate_above_100k():
    small = cost_usd("claude-haiku-5-5", Usage(input_tokens=100_000))
    big = cost_usd("claude-haiku-5-5", Usage(input_tokens=100_001))
    assert big > 4 * small


def test_cache_read_and_write_pricing():
    w = cost_usd("claude-haiku-5-5", Usage(cache_creation_input_tokens=100_000))
    r = cost_usd("claude-haiku-5-5", Usage(cache_read_input_tokens=100_000))
    assert w == pytest.approx(0.0125) and r == pytest.approx(0.001)


def test_auto_stop_refuses_before_spending(tmp_path):
    t = CostTracker(stop_at=4.50, hard_cap=5.00, ledger=tmp_path / "l.jsonl")
    t.reserve(4.0)
    t.settle(4.0, 4.4, "p")
    with pytest.raises(BudgetExceeded):
        t.reserve(0.2)
    assert t.spent == pytest.approx(4.4)


def test_ledger_resumes_spend(tmp_path):
    led = tmp_path / "l.jsonl"
    t = CostTracker(4.5, 5.0, led)
    t.reserve(1.0)
    t.settle(1.0, 0.75, "p")
    assert CostTracker(4.5, 5.0, led).spent == pytest.approx(0.75)


def test_upper_bound_is_pessimistic():
    assert upper_bound_cost("claude-haiku-5-5", 1000, 500, batch=False) >= cost_usd(
        "claude-haiku-5-5", Usage(input_tokens=1000, output_tokens=200))
