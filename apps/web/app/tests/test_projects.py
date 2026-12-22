import json
from dataclasses import replace

import pytest

from rageval.demo import demo_answers, demo_dataset
from rageval.evaluate import evaluate
from rageval.gate import Thresholds
from rageval.inputs import InputError
from rageval.report import build_report
from workbench.items import MAX_NAME_LENGTH, SavedItem, parse_export, to_export
from workbench.projects import (
    SavedRun,
    item_label,
    open_dataset,
    open_run,
    save_dataset,
    save_run,
    saved_datasets,
    saved_runs,
)

DATASET = demo_dataset()
RUN = evaluate(DATASET, demo_answers("toy-baseline"), "toy-baseline")
GUARDED = evaluate(DATASET, demo_answers("toy-guarded"), "toy-guarded")


def test_a_saved_run_opens_with_the_same_results() -> None:
    item = save_run(SavedRun(RUN, Thresholds()))
    assert item.tool == "rageval"
    assert item.name == f"toy-baseline on {DATASET.name}"
    assert open_run(item) == SavedRun(RUN, Thresholds())
    assert item_label(item) == f"{item.name} ({item.updated[:10]})"


def test_a_saved_run_keeps_its_verdict() -> None:
    strict = SavedRun(GUARDED, Thresholds(0.5, 0.2, fail_on_regression=True), RUN)
    opened = open_run(save_run(strict))
    assert opened == strict
    lenient = Thresholds(0.5, 0.2)
    assert not build_report(RUN).gate.passed
    assert build_report(RUN, lenient).gate.passed
    assert open_run(save_run(SavedRun(RUN, lenient))).thresholds == lenient


@pytest.mark.security
@pytest.mark.parametrize(
    "change",
    [
        {"thresholds": {"overall": 2, "critical": 1}},
        {"thresholds": {"overall": "x", "critical": 1}},
        {"thresholds": None},
        {"version": 2},
        {"run": {"format": "rageval-results"}},
    ],
)
def test_a_damaged_saved_run_is_refused(change: dict[str, object]) -> None:
    item = save_run(SavedRun(RUN, Thresholds()))
    damaged = replace(item, data=json.dumps(json.loads(item.data) | change))
    with pytest.raises(InputError):
        open_run(damaged)


def test_a_regression_rule_without_its_baseline_is_dropped() -> None:
    item = save_run(SavedRun(RUN, Thresholds()))
    document = json.loads(item.data)
    document["thresholds"]["fail_on_regression"] = True
    assert not open_run(replace(item, data=json.dumps(document))).thresholds.fail_on_regression


def test_a_saved_dataset_opens_with_the_same_cases() -> None:
    assert open_dataset(save_dataset(DATASET)) == DATASET


def test_saving_a_dataset_again_replaces_the_old_one() -> None:
    first = save_dataset(DATASET)
    assert save_dataset(DATASET, first.id).id == first.id
    assert save_dataset(DATASET).id != first.id


def test_runs_and_datasets_are_listed_apart() -> None:
    run, dataset = save_run(SavedRun(RUN, Thresholds())), save_dataset(DATASET)
    other = SavedItem("x", "relcert", "Other tool", "2026-01-01", "{}")
    damaged = SavedItem("y", "rageval", "Damaged", "2026-01-01", "[]")
    items = [run, dataset, other, damaged]
    assert saved_runs(items) == [run]
    assert saved_datasets(items) == [dataset]


def test_saved_work_survives_an_export_and_import() -> None:
    items = [save_run(SavedRun(RUN, Thresholds(), GUARDED)), save_dataset(DATASET)]
    assert parse_export(to_export(items).encode()) == items


def test_a_long_or_empty_name_is_made_to_fit() -> None:
    assert len(save_dataset(replace(DATASET, name="x" * 500)).name) == MAX_NAME_LENGTH
    assert save_dataset(replace(DATASET, name=" ")).name == "Untitled"


@pytest.mark.security
@pytest.mark.parametrize(
    "data",
    [
        "[]",
        "{}",
        json.dumps({"format": "rageval-dataset", "version": 1, "name": 5, "cases": []}),
        json.dumps({"format": "rageval-dataset", "version": 1, "name": "x", "cases": "!!python/object:os.system"}),
        json.dumps({"format": "rageval-dataset", "version": 1, "name": "x", "cases": [{"id": "a"}]}),
    ],
)
def test_a_damaged_dataset_is_refused(data: str) -> None:
    with pytest.raises(InputError):
        open_dataset(SavedItem("x", "rageval", "Damaged", "2026-01-01", data))
