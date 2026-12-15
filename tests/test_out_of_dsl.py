"""Out-of-DSL H2 test: question kinds the schema arm's query language cannot express,
and the schema:open strategy's behaviour (answer from the card or abstain; never raw rows)."""
from ctxfrontier.store import AnswerSpec
from ctxfrontier.strategies import make_strategy
from ctxfrontier.types import Response, Usage
from ctxfrontier.workloads import make_workload


def _items():
    return make_workload("w1_tabular").items("test", 800, 8, kinds=["median", "ratio", "either", "outlier"],
                                              distinct=True, max_tokens=2000)


def test_out_of_dsl_items_have_python_gold_and_distinct_questions():
    its = _items()
    assert len({i.question for i in its}) == len(its) == 8
    assert {i.params["qtype"] for i in its} == {"median", "ratio", "either", "outlier"}
    for i in its:
        assert i.gold and "_gold" not in str(i.oracle)
        assert i.params["equal_cap"] == 2000


def _run(strategy, item, text):
    st = make_strategy(strategy)
    for u in item.context["units"]:
        st.insert(u)
    gen = st.answer(item.question, AnswerSpec(item_id=item.item_id, equal_cap=2000))
    req = next(gen)
    try:
        gen.send(Response(text=text, usage=Usage(), model="m"))
    except StopIteration as e:
        return req, e.value
    raise AssertionError("one call expected")


def test_schema_open_prompt_and_answers():
    it = _items()[0]
    req, ans = _run("schema:open", it, "ANSWER: CANNOT_ANSWER")
    body = req.messages[0]["content"]
    assert "CANNOT_ANSWER" in body and "order_id" in body
    assert body.count("O-1") <= 6 and len(body) < 4000   # card examples + 3 sample rows, never the table
    assert ans == "ANSWER: CANNOT_ANSWER"
    assert _run("schema:open", it, "ANSWER: 210.5")[1] == "ANSWER: 210.5"
    assert _run("schema:open", it, 'QUERY: {"agg": "count"}')[1] == "ANSWER: 800"   # a forced query still runs


def test_plain_schema_prompt_unchanged():
    it = _items()[0]
    req, ans = _run("schema", it, "ANSWER: 210.5")
    assert "CANNOT_ANSWER" not in req.messages[0]["content"]
    assert ans == "ANSWER: INVALID_QUERY"
