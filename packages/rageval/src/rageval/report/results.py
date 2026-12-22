"""The JSON results file with a summary for other programs."""

from __future__ import annotations

from typing import Any

from rageval.evaluate import run_to_json
from rageval.metrics import Rate
from rageval.report.build import Report


def _rate(rate: Rate) -> dict[str, Any]:
    return {"passed": rate.passed, "total": rate.total, "rate": rate.value}


def _rates(rates: dict[str, Rate]) -> dict[str, Any]:
    return {name: _rate(rate) for name, rate in rates.items()}


def to_json(report: Report) -> str:
    """Writes the results file. A later run can use it as its baseline."""
    metrics, comparison = report.metrics, report.comparison
    summary: dict[str, Any] = {
        "created": report.created.isoformat(timespec="seconds"),
        "gate": {
            "passed": report.gate.passed,
            "reasons": report.gate.reasons,
            "min_overall": report.thresholds.overall,
            "min_critical": report.thresholds.critical,
            "fail_on_regression": report.thresholds.fail_on_regression,
        },
        "overall": _rate(metrics.overall),
        "critical": _rate(metrics.critical),
        "by_category": _rates(metrics.by_category),
        "by_severity": _rates(metrics.by_severity),
        "by_check": _rates(metrics.by_check),
        "refusal_accuracy": metrics.refusal_accuracy.value,
        "source_recall": metrics.source_recall,
        "grounding": metrics.grounding,
        "latency_ms": {"p50": metrics.latency_p50, "p95": metrics.latency_p95},
    }
    if comparison:
        summary["comparison"] = {
            "regressions": comparison.regressions,
            "fixes": comparison.fixes,
            "still_failing": comparison.still_failing,
            "added": comparison.added,
            "removed": comparison.removed,
            "changed_cases": comparison.changed_cases,
        }
    return run_to_json(report.run, summary)
