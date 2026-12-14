from ctxfrontier.store import extract_answer
from ctxfrontier.workloads import make_workload


def test_extract_answer_takes_last_answer_line():
    assert extract_answer("thinking...\nANSWER: 4\nANSWER: 5") == "5"
    assert extract_answer("no marker\nlast line") == "last line"
    assert extract_answer("") == ""


def test_numeric_and_text_scoring():
    w = make_workload("w2_support")
    assert w.score("1,234.00", "1234") == 1.0
    assert w.score("$12.5", "12.50") == 1.0
    assert w.score("12.6", "12.5") == 0.0
    assert w.score("The town is Kalo.", "kalo") == 1.0
    assert w.score("Kalo " + "x " * 50, "kalo") == 0.0      # long dumps are not rewarded
    assert w.score("", "kalo") == 0.0


def test_id_list_scoring_is_set_equality():
    w = make_workload("w1_tabular")
    assert w.score("O-10002, O-10001", "O-10001, O-10002") == 1.0
    assert w.score("O-10001", "O-10001, O-10002") == 0.0
