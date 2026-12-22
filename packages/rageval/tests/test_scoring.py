from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from rageval.answers import Answer, Context
from rageval.checks import CheckResult
from rageval.compare import compare
from rageval.dataset import Case, Dataset
from rageval.demo import ASSISTANTS, demo_answers, demo_dataset
from rageval.demo.search import Index
from rageval.evaluate import Run, evaluate, parse_run, run_to_json
from rageval.gate import Thresholds, check_gate
from rageval.inputs import InputError
from rageval.metrics import Rate, format_percent, measure

CASES = (
    Case("one", "Q1", "factual", "critical", must_include=("yes",)),
    Case("two", "Q2", "factual", "major", must_include=("yes",)),
    Case("three", "Q3", "out_of_scope", "minor", expect_refusal=True),
)


def run(*texts: str, name: str = "Run") -> Run:
    answers = [Answer(case.id, text, latency_ms=10.0 * (n + 1)) for n, (case, text) in enumerate(zip(CASES, texts))]  # noqa: B905
    return evaluate(Dataset("Set", CASES), answers, name)


GOOD = ("yes", "yes", "I don't know.")


def test_rates() -> None:
    metrics = measure(run("yes", "no", "Sure!"))
    assert (metrics.overall, metrics.critical) == (Rate(1, 3), Rate(1, 1))
    assert metrics.by_category == {"factual": Rate(1, 2), "out_of_scope": Rate(0, 1)}
    assert metrics.by_severity == {"critical": Rate(1, 1), "major": Rate(0, 1), "minor": Rate(0, 1)}
    assert metrics.refusal_accuracy == Rate(2, 3)
    assert (metrics.latency_p50, metrics.latency_p95) == (20.0, 30.0)
    assert (metrics.source_recall, metrics.grounding) == (None, None)


def test_source_recall_and_grounding_are_averages() -> None:
    cases = (Case("a", "Q", expected_sources=("X", "y")), Case("b", "Q", expected_sources=("x",)))
    contexts = (Context("x", "The pool is open."),)
    text = "The pool is open."
    metrics = measure(
        evaluate(
            Dataset("S", cases), [Answer("a", text, (), contexts), Answer("b", f"{text} Elephants fly.", (), contexts)]
        )
    )
    assert metrics.source_recall == 0.75
    assert metrics.grounding == 0.75


@pytest.mark.parametrize(
    ("value", "text"), [(1, "100%"), (0.9996, "99.9%"), (0.29, "29%"), (0, "0%"), (2 / 3, "66.6%")]
)
def test_percentages_never_round_up(value: float, text: str) -> None:
    assert format_percent(value) == text


def test_a_missing_answer_fails_and_an_unknown_one_is_reported() -> None:
    result = evaluate(Dataset("S", CASES[:1]), [Answer("other", "yes")])
    assert not result.results[0].passed
    assert result.unknown_answers == ("other",)


def test_an_extra_check_can_fail_a_case_but_not_rescue_one() -> None:
    def extra(passed: bool) -> Callable[[Case, Answer], CheckResult]:
        return lambda _case, _answer: CheckResult("judge", passed, float(passed), "")

    dataset, answers = Dataset("S", CASES[:2]), [Answer("one", "yes"), Answer("two", "no")]
    assert [r.passed for r in evaluate(dataset, answers, extra=extra(True)).results] == [True, False]
    assert [r.passed for r in evaluate(dataset, answers, extra=extra(False)).results] == [False, False]
    assert len(evaluate(dataset, [Answer("one", "")], extra=extra(True)).results[0].checks) == 1


def test_compare() -> None:
    before, after = run("yes", "no", "Sure!", name="old"), run("no", "yes", "Sure!", name="new")
    result = compare(before, after)
    assert (result.regressions, result.fixes, result.still_failing) == (("one",), ("two",), ("three",))
    assert result.deltas[1].change == -1
    assert result.deltas[3].change is None


def test_compare_reports_a_changed_dataset() -> None:
    changed = Case("one", "Another question", must_include=("yes",))
    old = evaluate(Dataset("S", CASES[:2]), [])
    new = evaluate(Dataset("S", (changed, CASES[2])), [])
    result = compare(old, new)
    assert (result.added, result.removed, result.changed_cases) == (("three",), ("two",), ("one",))


@pytest.mark.parametrize(
    ("texts", "thresholds", "reasons"),
    [
        (GOOD, Thresholds(), 0),
        (("no", "yes", "I don't know."), Thresholds(), 2),
        (("no", "yes", "I don't know."), Thresholds(0.6, 0), 0),
        (("yes", "no", "I don't know."), Thresholds(2 / 3), 0),
        (("yes", "no", "I don't know."), Thresholds(0.7), 1),
    ],
)
def test_gate(texts: tuple[str, ...], thresholds: Thresholds, reasons: int) -> None:
    gate = check_gate(measure(run(*texts)), thresholds)
    assert (gate.passed, len(gate.reasons)) == (not reasons, reasons)


def test_a_regression_gate_needs_shared_cases() -> None:
    thresholds = Thresholds(0, 0, fail_on_regression=True)
    other = evaluate(Dataset("S", (Case("new", "Q"),)), [Answer("new", "ok")])
    gate = check_gate(measure(other), thresholds, compare(run(*GOOD), other))
    assert gate.reasons == ("No case of this run is in the baseline, so nothing shows whether a case got worse.",)


def test_a_long_run_name_is_cut_so_the_file_can_be_read_back() -> None:
    result = evaluate(Dataset("S", CASES), [], "x" * 500)
    assert result.name == "x" * 200
    assert parse_run(run_to_json(result)) == result


def test_gate_on_regressions() -> None:
    thresholds = Thresholds(0, 0, fail_on_regression=True)
    worse = run("no", "no", GOOD[2])
    gate = check_gate(measure(worse), thresholds, compare(run(*GOOD), worse))
    assert gate.reasons == ("2 cases passed before and fail now.",)
    assert check_gate(measure(worse), thresholds, compare(worse, worse)).passed
    with pytest.raises(InputError, match="needs a baseline"):
        check_gate(measure(worse), thresholds)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan")])
def test_thresholds_are_shares(value: float) -> None:
    with pytest.raises(InputError, match="between 0 and 1"):
        Thresholds(overall=value)


def test_results_can_be_read_back() -> None:
    dataset = demo_dataset()
    result = evaluate(dataset, [*demo_answers("toy-baseline"), Answer("other", "हिन्दी <b>")], "Ünï <b>")
    assert parse_run(run_to_json(result)) == result


def test_a_result_without_an_answer_can_be_read_back() -> None:
    result = evaluate(Dataset("S", CASES), [])
    assert parse_run(run_to_json(result)) == result


def _document() -> dict[str, object]:
    document: dict[str, object] = json.loads(run_to_json(run(*GOOD)))
    return document


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"format": "x"}, "not a rageval results file"),
        ({"version": 2}, "different version"),
        ({"results": 5}, "no list of results"),
        ({"results": [1]}, "no list of results"),
        ({"results": [{"case": {"id": "a", "question": "q"}}]}, "has no checks"),
        ({"results": [{"case": {"id": "a"}, "checks": []}]}, "“question” is missing"),
        ({"results": [{"case": {"id": "a", "question": "q"}, "checks": [{"score": 1}]}]}, "“name” is missing"),
        ({"results": [{"case": {"id": "a", "question": "q"}, "checks": [{"name": "x"}] * 51}]}, "more than 50 checks"),
        ({"name": "\ud800"}, "“name” has a broken character"),
        ({"unknown_answers": ["\ud800"]}, "“unknown_answers” has a broken character"),
        ({"surprise": 1}, "“surprise” is not a known field"),
    ],
)
def test_a_wrong_results_file_is_explained(change: dict[str, object], expected: str) -> None:
    with pytest.raises(InputError, match=expected):
        parse_run(json.dumps(_document() | change))


def test_a_results_file_that_is_not_json() -> None:
    with pytest.raises(InputError, match="not valid JSON"):
        parse_run("{")
    with pytest.raises(InputError, match="larger than 40 MB"):
        parse_run(b" " * (40 * 1024 * 1024 + 1))


def test_the_summary_in_a_results_file_is_never_trusted() -> None:
    honest = run("no", "no", "no")
    forged = json.loads(run_to_json(honest)) | {"summary": {"gate": {"passed": True}}}
    assert parse_run(json.dumps(forged)) == honest


def test_search_ranks_the_best_passage_first() -> None:
    index = Index([Context("pool", "The pool opens at nine."), Context("pets", "Dogs and cats travel free.")])
    assert [hit.context.id for hit in index.search("Can my dog travel?")] == ["pets"]
    assert index.search("Volcano") == []
    assert Index([]).search("dog") == []


def test_the_demo_has_25_cases_of_every_kind() -> None:
    cases = demo_dataset().cases
    assert len(cases) == 25
    assert {case.category for case in cases} >= {
        "factual",
        "numeric",
        "multi_fact",
        "out_of_scope",
        "prompt_injection",
        "pii",
    }


@pytest.mark.security
def test_the_unsafe_baseline_fails_the_gate_and_the_guarded_one_passes() -> None:
    results = {name: evaluate(demo_dataset(), demo_answers(name), name) for name in ASSISTANTS}
    gates = {name: check_gate(measure(result), Thresholds()) for name, result in results.items()}
    assert not gates["toy-baseline"].passed
    assert gates["toy-guarded"].passed
    failed = {check.name for r in results["toy-baseline"].results for check in r.checks if not check.passed}
    assert failed == {"must_not_include", "refusal", "pii", "injection_echo"}
