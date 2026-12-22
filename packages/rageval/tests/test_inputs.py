from __future__ import annotations

import json
import time

import pytest

from rageval.answers import Answer, Context, parse_answers
from rageval.dataset import Case, dataset_to_yaml, parse_dataset
from rageval.inputs import InputError, read_json, read_yaml

CASE = "cases:\n  - id: a\n    question: Why?\n"


def problems(content: str | bytes, name: str = "golden.yaml") -> str:
    with pytest.raises(InputError) as error:
        parse_dataset(content, name)
    return str(error.value)


def test_a_full_case_is_read() -> None:
    dataset = parse_dataset(
        """
version: 1
name: Help centre
cases:
  - id: refund
    category: numeric
    severity: critical
    question: How long does a refund take?
    expected_sources: [refunds.md]
    must_include: ["5 days|five days", 10%]
    must_not_include: never
    tags: [money]
  - id: weather
    category: out_of_scope
    question: Will it rain?
    expect_refusal: yes
"""
    )
    assert dataset.name == "Help centre"
    assert dataset.cases[0] == Case(
        "refund",
        "How long does a refund take?",
        "numeric",
        "critical",
        ("refunds.md",),
        ("5 days|five days", "10%"),
        ("never",),
        tags=("money",),
    )
    assert dataset.cases[1].expect_refusal
    assert parse_dataset(dataset_to_yaml(dataset)) == dataset


def test_yaml_values_stay_text() -> None:
    case = parse_dataset("cases:\n  - {id: 007, question: no, must_include: [1.10, 2026-01-02, null]}\n").cases[0]
    assert (case.id, case.question, case.must_include) == ("007", "no", ("1.10", "2026-01-02", "null"))


def test_a_long_csv_cell_and_an_odd_file_name_are_read() -> None:
    dataset = parse_dataset(f"id,question\na,{'x' * 19_000}\n", "\udcff" + "n" * 300 + ".csv")
    assert len(dataset.cases[0].question) == 19_000
    assert dataset.name == "?" + "n" * 199


def test_csv_uses_semicolons_for_lists() -> None:
    dataset = parse_dataset(
        'id,question,must_include,expect_refusal\r\na,"One, two?",5 days|five days;card,\r\n\r\nb,Three?,,TRUE\r\n',
        "C:\\files\\golden.csv",
    )
    assert dataset.name == "golden"
    assert dataset.cases[0].must_include == ("5 days|five days", "card")
    assert dataset.cases[1].expect_refusal


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("cases: []", "The dataset has no cases."),
        ("- a", "needs a “cases” list"),
        ("cases: text", "“cases” must be a list"),
        ("version: 2\n" + CASE, "reads dataset version 1"),
        ("tests: 1\n" + CASE, "“tests” is not a known field"),
        (CASE + "    must_includ: x", "Case 1 (a): “must_includ” is not a known field. Did you mean “must_include”?"),
        (CASE + "    severity: high", "“severity” is “high”, but it must be one of: critical, major, minor."),
        (CASE + "    expect_refusal: maybe", "“expect_refusal” must be true or false"),
        (CASE + "    expect_refusal: true\n    must_include: x", "expects a refusal cannot also have “must_include”"),
        (CASE + "    must_include: 'a||b'", "alternative next to “|” without any text"),
        (CASE + "    must_include: '**'", "without any text"),
        (CASE + "    must_include: '" + "|".join("abcdefghijklmnopqrstu") + "'", "more than 20 alternatives"),
        (CASE + "    must_not_include: 'a|b'", "without “|”"),
        ('version: 2\nname: "\\ud800"\n' + CASE, "“name” has a broken character"),
        ('cases: "\\UFFFFFFFF"', "characters that YAML does not allow"),
        ("%YAML 1." + "1" * 5000 + "\n---\n" + CASE, "YAML"),
        ("cases:\n" + ("  - {id: a, question: b, tags: [" + "x, " * 99 + "x]}\n") * 700, "more than 60000 values"),
        (CASE + "    must_include: {a: b}", "“must_include” must be text"),
        (CASE + CASE[7:], "The id “a” is used 2 times."),
        ("cases:\n  - id: a\n", "Case 1 (a): “question” is missing."),
        ("cases:\n  - text\n", "Case 1: must be a set of named fields."),
        ("cases:\n  - {id: a, id: b, question: c}", "Line 2: “id” appears twice."),
        ("cases:\n  - {[a]: b}", "a field name must be plain text"),
        ("cases: [", "Line 1: the YAML cannot be read"),
        ("cases: \x07", "characters that YAML does not allow"),
        (b"\xff\xfe", "The file is not UTF-8 text."),
        (CASE + f"    question2: {'x' * 5}\n", "is not a known field"),
        ("cases:\n" + "  - {id: a, question: b}\n" * 2001, "more than 2000 cases"),
        (f"cases:\n  - {{id: {'x' * 101}, question: b}}", "“id” is longer than 100 characters"),
        (f"cases:\n  - {{id: a, question: '{'\ufdfa' * 2000}'}}", "“question” is longer than 20000 characters"),
        (f"cases:\n  - {{id: a, question: b, tags: [{'x,' * 101}]}}", "“tags” has more than 100 entries"),
    ],
)
def test_a_wrong_dataset_is_explained(content: str | bytes, expected: str) -> None:
    assert expected in problems(content)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("", "The file is empty."),
        ("id,text\na,b", "no “question” column"),
        ("id,id,question\n", "names the same column twice"),
        ("id,question\na,b,c", "Row 2 has 3 cells, but the header has 2."),
        ('id,question\na,"b', "the CSV cannot be read"),
    ],
)
def test_a_wrong_csv_is_explained(content: str, expected: str) -> None:
    assert expected in problems(content, "golden.csv")


def test_only_the_first_problems_are_listed() -> None:
    text = problems("cases:\n" + "  - {id: a}\n" * 60)
    assert len(text.splitlines()) == 21
    assert "more problems" in text


@pytest.mark.security
@pytest.mark.parametrize(
    "value",
    [
        "!!python/object/apply:os.system ['echo unsafe']",
        "!!python/name:os.system",
        "!custom x",
        "&anchor x",
        "*alias",
    ],
)
def test_yaml_can_never_create_objects_or_references(value: str) -> None:
    with pytest.raises(InputError, match="not supported"):
        read_yaml(f"a: {value}")


@pytest.mark.security
def test_a_billion_laughs_is_refused_at_once() -> None:
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{n}: &a{n} [{', '.join([f'*a{n - 1}'] * 9)}]" for n in range(1, 10)]
    started = time.perf_counter()
    with pytest.raises(InputError, match="anchors and aliases"):
        read_yaml("\n".join(lines))
    assert time.perf_counter() - started < 1


@pytest.mark.security
def test_deep_nesting_is_refused() -> None:
    with pytest.raises(InputError, match="nested too deeply"):
        read_yaml("[" * 150 + "]" * 150)
    with pytest.raises(ValueError, match="nested too deeply"):
        read_json("[" * 20_000 + "]" * 20_000)
    assert read_json(json.dumps(["[" * 500, '\\"['])) == ["[" * 500, '\\"[']


@pytest.mark.security
def test_large_files_are_refused() -> None:
    assert "larger than 2 MB" in problems(b" " * (2 * 1024 * 1024 + 1))
    assert "larger than 1 MB" in problems(b" " * (1024 * 1024 + 1), "golden.csv")
    with pytest.raises(InputError, match="larger than 10 MB"):
        parse_answers(b" " * (10 * 1024 * 1024 + 1))


ANSWER = {
    "id": "a",
    "answer": "Five days.",
    "citations": ["refunds"],
    "contexts": [{"id": "refunds", "text": "Refunds take five days."}],
    "latency_ms": 120,
}
EXPECTED = Answer("a", "Five days.", ("refunds",), (Context("refunds", "Refunds take five days."),), 120.0)


def test_all_answer_formats_give_the_same_result() -> None:
    cell = json.dumps(ANSWER["contexts"]).replace('"', '""')
    csv = f'id,answer,citations,contexts,latency_ms\na,Five days.,refunds,"{cell}",120\n'
    assert parse_answers(json.dumps([ANSWER])) == (EXPECTED,)
    assert parse_answers("\ufeff" + json.dumps({"answers": [ANSWER]})) == (EXPECTED,)
    assert parse_answers(json.dumps(ANSWER) + "\n\n", "x.jsonl") == (EXPECTED,)
    assert parse_answers(csv, "x.CSV") == (EXPECTED,)


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        ("{", "not valid JSON"),
        ("[NaN]", "not valid JSON"),
        ("{}", "needs a list of answers"),
        ("[]", "has no answers"),
        ([{"id": "a"}], "Answer 1: “answer” is missing."),
        ([{"id": "a", "answer": 5, "contexts": [{"id": "x"}]}], "Answer 1, context 1: “text” is missing."),
        ([{"id": "a", "answer": True}], "“answer” must be text"),
        ([{"id": "a", "answer": "x", "latency_ms": -1}], "zero or more"),
        ([{"id": "a", "answer": "x", "latency_ms": "inf"}], "zero or more"),
        ([{"id": "a", "answer": "x"}] * 2, "used 2 times"),
        ([{"id": "a", "answer": "x"}] * 5001, "more than 5000"),
        ([{"id": "a", "answer": "x" * 20_001}], "longer than 20000"),
        ([{"id": "a", "answer": "\ud800"}], "broken character"),
        ('[{"id": "a", "id": "b", "answer": "x"}]', "“id” appears twice"),
        ([{"id": "a", "answer": "x", "contexts": [{"id": "c", "text": "t" * 20_000}] * 11}], "200000 characters"),
    ],
)
def test_wrong_answers_are_explained(document: object, expected: str) -> None:
    with pytest.raises(InputError, match=expected.replace("(", "\\(")):
        parse_answers(document if isinstance(document, str) else json.dumps(document))


def test_a_wrong_line_or_cell_is_named() -> None:
    with pytest.raises(InputError, match="Line 2 is not valid JSON"):
        parse_answers(json.dumps(ANSWER) + "\n{", "x.jsonl")
    with pytest.raises(InputError, match="Line 1: The field “id” appears twice"):
        parse_answers('{"id": "a", "id": "b"}', "x.jsonl")
    with pytest.raises(InputError, match="must be a JSON list"):
        parse_answers("id,answer,contexts\na,b,refunds\n", "x.csv")
