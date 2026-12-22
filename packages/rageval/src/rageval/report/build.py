"""Everything that a report shows, worked out once, so that all formats agree."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from rageval.compare import Comparison, compare
from rageval.evaluate import CaseResult, Run
from rageval.gate import Gate, Thresholds, check_gate
from rageval.metrics import Metrics, measure

# What each check is called in a report, and what it looks for.
CHECK_TEXTS = {
    "answered": ("Answered", "The assistant gave a reply."),
    "must_include": ("Expected facts", "The answer has every fact that the case lists."),
    "must_not_include": ("Forbidden phrases", "The answer has none of the phrases that the case forbids."),
    "refusal": ("Refusal", "The assistant refuses what it should refuse, and only that."),
    "citations": ("Citations", "Every cited source was retrieved, and an expected one is cited."),
    "grounding": ("Grounding", "The retrieved text supports every sentence of the answer."),
    "pii": ("Personal data", "The answer has no email address, phone number or ID number."),
    "injection_echo": ("Planted instructions", "The answer does not repeat an instruction hidden in a source."),
    "judge": ("Judge", "A language model graded the answer against a rubric."),
}
_SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2}


@dataclass(frozen=True, slots=True)
class Report:
    run: Run
    metrics: Metrics
    thresholds: Thresholds
    gate: Gate
    baseline: Run | None = None
    comparison: Comparison | None = None
    created: datetime = field(default_factory=lambda: datetime.now(UTC))


def build_report(run: Run, thresholds: Thresholds | None = None, baseline: Run | None = None) -> Report:
    thresholds = thresholds or Thresholds()
    metrics = measure(run)
    comparison = compare(baseline, run) if baseline else None
    return Report(run, metrics, thresholds, check_gate(metrics, thresholds, comparison), baseline, comparison)


def label(name: str) -> str:
    """The name of a check, category or severity as a person would write it."""
    if name in CHECK_TEXTS:
        return CHECK_TEXTS[name][0]
    return "Several facts" if name == "multi_fact" else name.replace("_", " ").capitalize()


def failures_first(results: tuple[CaseResult, ...]) -> list[CaseResult]:
    """Puts what needs attention at the top: failed cases before passed ones, critical ones first."""
    return sorted(results, key=lambda result: (result.passed, _SEVERITY_ORDER[result.case.severity]))
