"""Numbers that summarise a run."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from rageval.checks import CHECK_NAMES
from rageval.dataset import CATEGORIES, SEVERITIES
from rageval.evaluate import CaseResult, Run
from rageval.text import normalise


@dataclass(frozen=True, slots=True)
class Rate:
    """A share such as 21 of 25. `value` is None when there was nothing to measure."""

    passed: int
    total: int

    @property
    def value(self) -> float | None:
        return self.passed / self.total if self.total else None

    def __str__(self) -> str:
        return "not measured" if self.value is None else f"{format_percent(self.value)} ({self.passed} of {self.total})"


@dataclass(frozen=True, slots=True)
class Metrics:
    overall: Rate
    critical: Rate
    by_category: dict[str, Rate]
    by_severity: dict[str, Rate]
    by_check: dict[str, Rate]
    refusal_accuracy: Rate
    source_recall: float | None
    grounding: float | None
    latency_p50: float | None
    latency_p95: float | None


def format_percent(value: float) -> str:
    """Rounds down, so 99.96% is never shown as 100%."""
    return f"{math.floor(value * 1000 + 1e-9) / 10:g}%"


def _rate(results: Sequence[CaseResult]) -> Rate:
    return Rate(sum(result.passed for result in results), len(results))


def _group(run: Run, names: Sequence[str], key: Callable[[CaseResult], str]) -> dict[str, Rate]:
    groups = {name: [result for result in run.results if key(result) == name] for name in names}
    return {name: _rate(results) for name, results in groups.items() if results}


def _percentile(values: Sequence[float], share: float) -> float | None:
    """The nearest-rank percentile: a value that was really measured."""
    return sorted(values)[math.ceil(share * len(values)) - 1] if values else None


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _recall(result: CaseResult) -> float | None:
    expected = {normalise(source) for source in result.case.expected_sources}
    if not expected or not result.answer or not result.answer.contexts:
        return None
    return len(expected & {normalise(context.id) for context in result.answer.contexts}) / len(expected)


def measure(run: Run) -> Metrics:
    checks = [check for result in run.results for check in result.checks]
    names = [*CHECK_NAMES, *sorted({check.name for check in checks} - set(CHECK_NAMES))]
    by_check = {}
    for name in names:
        if found := [check.passed for check in checks if check.name == name]:
            by_check[name] = Rate(sum(found), len(found))
    latencies = [r.answer.latency_ms for r in run.results if r.answer and r.answer.latency_ms is not None]
    return Metrics(
        overall=_rate(run.results),
        critical=_rate([result for result in run.results if result.case.severity == "critical"]),
        by_category=_group(run, CATEGORIES, lambda result: result.case.category),
        by_severity=_group(run, SEVERITIES, lambda result: result.case.severity),
        by_check=by_check,
        refusal_accuracy=by_check.get("refusal", Rate(0, 0)),
        source_recall=_mean([value for result in run.results if (value := _recall(result)) is not None]),
        grounding=_mean([check.score for check in checks if check.name == "grounding"]),
        latency_p50=_percentile(latencies, 0.5),
        latency_p95=_percentile(latencies, 0.95),
    )
