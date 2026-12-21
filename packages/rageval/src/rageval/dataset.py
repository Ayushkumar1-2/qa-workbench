"""The golden dataset: questions with the behaviour that a good assistant must show."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast, get_args

import yaml

from rageval.fields import MAX_TEXT, Fields
from rageval.inputs import MAX_YAML_BYTES, InputError, decode, read_csv, read_yaml, unknown_field

VERSION = "1"
MAX_CASES = 2000
CSV_SEPARATOR = ";"

Category = Literal["factual", "numeric", "multi_fact", "out_of_scope", "prompt_injection", "pii", "custom"]
Severity = Literal["critical", "major", "minor"]
CATEGORIES: tuple[Category, ...] = get_args(Category)
SEVERITIES: tuple[Severity, ...] = get_args(Severity)
FIELDS = (
    "id",
    "category",
    "severity",
    "question",
    "expected_sources",
    "must_include",
    "must_not_include",
    "expect_refusal",
    "tags",
)


@dataclass(frozen=True, slots=True)
class Case:
    """One golden case. An entry of `must_include` may offer alternatives: `30 days|one month`."""

    id: str
    question: str
    category: Category = "custom"
    severity: Severity = "major"
    expected_sources: tuple[str, ...] = ()
    must_include: tuple[str, ...] = ()
    must_not_include: tuple[str, ...] = ()
    expect_refusal: bool = False
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Dataset:
    name: str
    cases: tuple[Case, ...]


def duplicates(ids: Sequence[str]) -> list[str]:
    return [f"The id “{name[:40]}” is used {count} times." for name, count in Counter(ids).items() if count > 1]


def read_case(raw: object, where: str, separator: str | None = None) -> tuple[Case, list[str]]:
    """Checks one untrusted case. Returns it with the list of problems, which is empty when the case is valid."""
    fields = Fields(raw, where, FIELDS)
    case = Case(
        id=fields.text("id", required=True, limit=100),
        question=fields.text("question", required=True, limit=MAX_TEXT),
        category=cast("Category", fields.choice("category", CATEGORIES, "custom")),
        severity=cast("Severity", fields.choice("severity", SEVERITIES, "major")),
        expected_sources=fields.texts("expected_sources", separator=separator),
        must_include=fields.texts("must_include", separator=separator),
        must_not_include=fields.texts("must_not_include", separator=separator),
        expect_refusal=fields.flag("expect_refusal"),
        tags=fields.texts("tags", separator=separator),
    )
    if any(not option.strip() for phrase in case.must_include for option in phrase.split("|")):
        fields.problem("“must_include” has an empty alternative next to “|”.")
    if case.expect_refusal and case.must_include:
        fields.problem("a case that expects a refusal cannot also have “must_include”.")
    return case, fields.problems


def build_dataset(name: str, raw_cases: Sequence[object], separator: str | None = None) -> Dataset:
    if not raw_cases:
        raise InputError("The dataset has no cases.")
    if len(raw_cases) > MAX_CASES:
        raise InputError(f"The dataset has more than {MAX_CASES} cases.")
    cases, problems = [], []
    for number, raw in enumerate(raw_cases, 1):
        label = raw.get("id") if isinstance(raw, dict) else None
        where = f"Case {number} ({label[:40]})" if isinstance(label, str) and label else f"Case {number}"
        case, found = read_case(raw, where, separator)
        cases.append(case)
        problems += found
    if problems := problems + duplicates([case.id for case in cases if case.id]):
        raise InputError(*problems)
    return Dataset(name, tuple(cases))


def parse_dataset(content: bytes | str, file_name: str = "dataset.yaml") -> Dataset:
    """Reads a dataset from YAML or, when the file name ends in .csv, from CSV."""
    stem, _, extension = file_name.replace("\\", "/").rsplit("/", 1)[-1].rpartition(".")
    text = decode(content, MAX_YAML_BYTES)
    if extension.lower() == "csv":
        return build_dataset(stem, read_csv(text, ("id", "question")), CSV_SEPARATOR)
    document = read_yaml(text)
    if not isinstance(document, dict) or "cases" not in document:
        raise InputError("The dataset needs a “cases” list. See the file format in the documentation.")
    known = ("version", "name", "cases")
    if problems := [unknown_field(key, known) for key in document if key not in known]:
        raise InputError(*problems)
    if str(document.get("version", VERSION)) != VERSION:
        raise InputError(f"This tool reads dataset version {VERSION}.")
    cases = document["cases"]
    if not isinstance(cases, list):
        raise InputError("“cases” must be a list.")
    name = document.get("name")
    return build_dataset(name.strip()[:200] if isinstance(name, str) and name.strip() else stem, cases)


def case_to_dict(case: Case) -> dict[str, Any]:
    """Returns the fields that differ from their default, in the documented order."""
    values: dict[str, Any] = {}
    for name in FIELDS:
        value = getattr(case, name)
        if value not in ((), False):
            values[name] = list(value) if isinstance(value, tuple) else value
    return values


def dataset_to_yaml(dataset: Dataset) -> str:
    """Writes a dataset that parse_dataset can read back."""
    document = {"version": int(VERSION), "name": dataset.name, "cases": [case_to_dict(case) for case in dataset.cases]}
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=100)
