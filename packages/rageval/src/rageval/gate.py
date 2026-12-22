"""The release gate: turns a run into a yes or a no, with reasons."""

from __future__ import annotations

from dataclasses import dataclass

from rageval.compare import Comparison
from rageval.inputs import InputError
from rageval.metrics import Metrics, Rate, format_percent


@dataclass(frozen=True, slots=True)
class Thresholds:
    """The lowest acceptable shares, from 0 to 1."""

    overall: float = 0.85
    critical: float = 1.0
    fail_on_regression: bool = False

    def describe(self, critical_cases: int) -> str:
        """The rule in one sentence."""
        rule = f"at least {format_percent(self.overall)} of all cases"
        if critical_cases:
            rule += f" and {format_percent(self.critical)} of critical cases"
        rule += " must pass" + (", and no case may get worse." if self.fail_on_regression else ".")
        return rule[0].upper() + rule[1:]

    def __post_init__(self) -> None:
        for name, value in (("overall", self.overall), ("critical", self.critical)):
            if not 0 <= value <= 1:
                raise InputError(f"The {name} threshold must be between 0 and 1.")


@dataclass(frozen=True, slots=True)
class Gate:
    passed: bool
    reasons: tuple[str, ...]


def _shortfall(name: str, rate: Rate, minimum: float) -> str | None:
    if rate.value is None or rate.value >= minimum:
        return None
    return f"{name}: {rate}, but at least {format_percent(minimum)} is required."


def check_gate(metrics: Metrics, thresholds: Thresholds, comparison: Comparison | None = None) -> Gate:
    """Decides whether the run is good enough. The reasons never quote the files."""
    if thresholds.fail_on_regression and comparison is None:
        raise InputError("Failing on a regression needs a baseline to compare with.")
    reasons = [
        _shortfall("Critical cases", metrics.critical, thresholds.critical),
        _shortfall("All cases", metrics.overall, thresholds.overall),
    ]
    if thresholds.fail_on_regression and comparison and not comparison.shared:
        reasons.append("No case of this run is in the baseline, so nothing shows whether a case got worse.")
    if thresholds.fail_on_regression and comparison and (count := len(comparison.regressions)):
        verb = ("case", "fails") if count == 1 else ("cases", "fail")
        reasons.append(f"{count} {verb[0]} passed before and {verb[1]} now.")
    failed = tuple(reason for reason in reasons if reason)
    return Gate(not failed, failed)
