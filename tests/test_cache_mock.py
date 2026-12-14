from ctxfrontier.backends.mock import MockBackend
from ctxfrontier.cache import DiskCache
from ctxfrontier.types import Request


def _req(ctx="fact: the code is 42", cache=False):
    return Request(system=ctx if cache else "s", messages=[{"role": "user", "content": ctx}],
                   cache_system=cache,
                   meta={"oracle": {"emit": "ANSWER: 42", "evidence": ["code is 42"], "fallback": "ANSWER: UNKNOWN"}})


def test_mock_is_deterministic_and_reports_usage():
    m = MockBackend()
    a, b = m.complete(_req(), "mock-model", {}), m.complete(_req(), "mock-model", {})
    assert a.text == b.text and a.usage.input_tokens > 0 and a.cost_usd > 0 and a.ttft_s > 0


def test_mock_needs_evidence_in_prompt():
    m = MockBackend(noise=0.0)
    assert m.complete(_req("nothing here"), "mock-model", {}).text == "ANSWER: UNKNOWN"


def test_mock_simulates_prompt_cache():
    m = MockBackend()
    first = m.complete(_req("fact: the code is 42 " * 50, cache=True), "mock-model", {})
    second = m.complete(_req("fact: the code is 42 " * 50, cache=True), "mock-model", {})
    assert first.usage.cache_creation_input_tokens > 0 and second.usage.cache_read_input_tokens > 0
    assert second.cost_usd < first.cost_usd


def test_disk_cache_roundtrip(tmp_path):
    c = DiskCache(tmp_path)
    r = MockBackend().complete(_req(), "mock-model", {})
    k = _req().cache_key("m", {}, 0, "quality")
    assert c.get(k) is None
    c.put(k, r)
    got = c.get(k)
    assert got.text == r.text and got.cached is True
