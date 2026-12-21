"""Compares a run with an earlier one, the baseline."""

from __future__ import annotations

from dataclasses import dataclass

from rageval.evaluate import Run
from rageval.metrics import measure


@dataclass(frozen=True, slots=True)
class Delta:
    """One number in both runs. None means that it was not measured."""

    name: str
    before: float | None
    after: float | None

    @property
    def change(self) -> float | None:
        return None if self.before is None or self.after is None else self.after - self.before


@dataclass(frozen=True, slots=True)
class Comparison:
    """Case ids by what happened to them. `changed_cases` have a different definition, so read them with care."""

    regressions: tuple[str, ...]
    fixes: tuple[str, ...]
    still_failing: tuple[str, ...]
    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed_cases: tuple[str, ...]
    deltas: tuple[Delta, ...]


def compare(baseline: Run, current: Run) -> Comparison:
    before = {result.case.id: result for result in baseline.results}
    after = {result.case.id: result for result in current.results}
    shared = [case_id for case_id in after if case_id in before]

    def where(passed_before: bool, passed_after: bool) -> tuple[str, ...]:
        wanted = (passed_before, passed_after)
        return tuple(case_id for case_id in shared if (before[case_id].passed, after[case_id].passed) == wanted)

    old, new = measure(baseline), measure(current)
    return Comparison(
        regressions=where(True, False),
        fixes=where(False, True),
        still_failing=where(False, False),
        added=tuple(case_id for case_id in after if case_id not in before),
        removed=tuple(case_id for case_id in before if case_id not in after),
        changed_cases=tuple(case_id for case_id in shared if before[case_id].case != after[case_id].case),
        deltas=(
            Delta("Pass rate", old.overall.value, new.overall.value),
            Delta("Critical pass rate", old.critical.value, new.critical.value),
            Delta("Refusal accuracy", old.refusal_accuracy.value, new.refusal_accuracy.value),
            Delta("Source recall", old.source_recall, new.source_recall),
            Delta("Grounding", old.grounding, new.grounding),
        ),
    )
