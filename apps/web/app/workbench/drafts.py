"""The dataset that is being edited. Every change gives a new draft, so an undo only has to bring back the old one."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from rageval.dataset import MAX_CASES, Case, Dataset, read_case
from rageval.inputs import InputError


@dataclass(frozen=True, slots=True)
class Draft:
    name: str = "My dataset"
    cases: tuple[Case, ...] = ()
    item_id: str | None = None  # where it is saved in the browser

    def dataset(self) -> Dataset:
        return Dataset(self.name.strip() or "My dataset", self.cases)

    def find(self, case_id: str | None) -> Case | None:
        return next((case for case in self.cases if case.id == case_id), None)

    def without(self, case_id: str) -> Draft:
        return replace(self, cases=tuple(case for case in self.cases if case.id != case_id))

    def with_case(self, values: Mapping[str, object], replaces: str | None = None) -> Draft:
        """Adds a case, or puts it in the place of the case with the id `replaces`. Raises InputError if it is wrong."""
        case, problems = read_case({name: value for name, value in values.items() if value}, "This case")
        is_new = self.find(replaces) is None
        if case.id != replaces and self.find(case.id):
            problems.append(f"Another case already has the id “{case.id[:40]}”.")
        if is_new and len(self.cases) >= MAX_CASES:
            problems.append(f"A dataset can have up to {MAX_CASES} cases.")
        if problems:
            raise InputError(*problems)
        if is_new:
            return replace(self, cases=(*self.cases, case))
        return replace(self, cases=tuple(case if old.id == replaces else old for old in self.cases))


def lines(text: str) -> list[str]:
    """Reads a text box with one entry per line."""
    return [line.strip() for line in text.splitlines() if line.strip()]
