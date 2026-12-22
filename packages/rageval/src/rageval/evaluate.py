"""Runs the checks over a whole dataset, and reads and writes the results file."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from rageval.answers import MAX_ANSWERS, Answer, build_answers
from rageval.checks import CheckResult, run_checks
from rageval.dataset import MAX_NAME, Case, Dataset, build_dataset, case_to_dict, short_name
from rageval.fields import Fields
from rageval.inputs import InputError, decode, read_json

FORMAT = "rageval-results"
VERSION = 1
MAX_BYTES = 40 * 1024 * 1024  # a results file holds the dataset and the answers, and quotes some text again
MAX_CHECKS = 50


@dataclass(frozen=True, slots=True)
class CaseResult:
    case: Case
    answer: Answer | None
    checks: tuple[CheckResult, ...]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)


@dataclass(frozen=True, slots=True)
class Run:
    """The results of one evaluation. `unknown_answers` are ids that the dataset does not have."""

    name: str
    dataset: str
    results: tuple[CaseResult, ...]
    unknown_answers: tuple[str, ...] = ()


ExtraCheck = Callable[[Case, Answer], CheckResult]


def evaluate(dataset: Dataset, answers: Sequence[Answer], name: str = "Run", extra: ExtraCheck | None = None) -> Run:
    """Checks every case. A case without an answer fails, so a crashed assistant cannot pass by staying silent.

    `extra` adds one more check to every case that has an answer. It can only make a case fail, never pass.
    """
    by_id = {answer.id: answer for answer in answers}
    results = []
    for case in dataset.cases:
        answer = by_id.pop(case.id, None)
        checks: tuple[CheckResult, ...]
        if answer is None:
            checks = (CheckResult("answered", False, 0.0, "The answers file has no answer for this case."),)
        else:
            checks = run_checks(case, answer)
            if extra and answer.answer:
                checks += (extra(case, answer),)
        results.append(CaseResult(case, answer, checks))
    return Run(short_name(name), dataset.name, tuple(results), tuple(by_id))


def run_to_dict(run: Run, summary: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The content of the results file. The summary is for other programs: reading ignores it and works it out again."""
    return {
        "format": FORMAT,
        "version": VERSION,
        "name": run.name,
        "dataset": run.dataset,
        "unknown_answers": run.unknown_answers,
        "summary": summary or {},
        "results": [
            {
                "case": case_to_dict(result.case),
                "answer": asdict(result.answer) if result.answer else None,
                "checks": [asdict(check) for check in result.checks],
            }
            for result in run.results
        ],
    }


def run_to_json(run: Run, summary: Mapping[str, Any] | None = None) -> str:
    """Writes the results file, which can serve as the baseline of a later comparison."""
    return json.dumps(run_to_dict(run, summary), indent=1, ensure_ascii=False)


def _check(raw: object, where: str) -> CheckResult:
    fields = Fields(raw, where, ("name", "passed", "score", "detail"))
    check = CheckResult(
        fields.text("name", required=True, limit=100),
        fields.flag("passed"),
        min(fields.number("score") or 0.0, 1.0),
        fields.text("detail"),
    )
    if fields.problems:
        raise InputError(*fields.problems)
    return check


def parse_run(content: bytes | str) -> Run:
    """Reads a results file. It is untrusted, like every other file."""
    try:
        document = read_json(decode(content, MAX_BYTES))
    except InputError:
        raise
    except ValueError:
        raise InputError("The file is not valid JSON.") from None
    return read_run(document)


def read_run(document: object) -> Run:
    """Checks the parsed content of a results file."""
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise InputError("This is not a rageval results file.")
    if document.get("version") != VERSION:
        raise InputError("The results file comes from a different version of rageval.")
    raw_results = document.get("results")
    if not isinstance(raw_results, list) or not all(isinstance(raw, dict) for raw in raw_results):
        raise InputError("The results file has no list of results.")
    known = ("format", "version", "name", "dataset", "unknown_answers", "summary", "results")
    fields = Fields(document, "The results file", known)
    name, dataset_name = fields.text("name", limit=MAX_NAME), fields.text("dataset", limit=MAX_NAME)
    unknown = fields.texts("unknown_answers", limit=100, most=MAX_ANSWERS)
    if fields.problems:
        raise InputError(*fields.problems)
    dataset = build_dataset(dataset_name or "Untitled", [raw.get("case") for raw in raw_results])
    given = [raw["answer"] for raw in raw_results if raw.get("answer") is not None]
    answers = {answer.id: answer for answer in build_answers(given)} if given else {}
    results = []
    for case, raw in zip(dataset.cases, raw_results, strict=True):
        checks = raw.get("checks")
        if not isinstance(checks, list) or not checks:
            raise InputError(f"The result for “{case.id[:40]}” has no checks.")
        if len(checks) > MAX_CHECKS:
            raise InputError(f"The result for “{case.id[:40]}” has more than {MAX_CHECKS} checks.")
        found = tuple(_check(check, f"Result {case.id[:40]}") for check in checks)
        results.append(CaseResult(case, answers.get(case.id), found))
    return Run(name or "Run", dataset.name, tuple(results), unknown)
