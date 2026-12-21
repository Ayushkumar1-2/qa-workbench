import json
from dataclasses import replace

import pytest

from rageval.demo import demo_answers, demo_dataset
from rageval.evaluate import evaluate
from rageval.inputs import InputError
from workbench.items import MAX_NAME_LENGTH, SavedItem, parse_export, to_export
from workbench.projects import open_dataset, open_run, save_dataset, save_run, saved_datasets, saved_runs

DATASET = demo_dataset()
RUN = evaluate(DATASET, demo_answers("toy-baseline"), "toy-baseline")


def test_a_saved_run_opens_with_the_same_results() -> None:
    item = save_run(RUN)
    assert item.tool == "rageval"
    assert item.name == f"toy-baseline on {DATASET.name}"
    assert open_run(item) == RUN


def test_a_saved_dataset_opens_with_the_same_cases() -> None:
    assert open_dataset(save_dataset(DATASET)) == DATASET


def test_saving_a_dataset_again_replaces_the_old_one() -> None:
    first = save_dataset(DATASET)
    assert save_dataset(DATASET, first.id).id == first.id
    assert save_dataset(DATASET).id != first.id


def test_runs_and_datasets_are_listed_apart() -> None:
    run, dataset = save_run(RUN), save_dataset(DATASET)
    other = SavedItem("x", "relcert", "Other tool", "2026-01-01", "{}")
    damaged = SavedItem("y", "rageval", "Damaged", "2026-01-01", "[]")
    items = [run, dataset, other, damaged]
    assert saved_runs(items) == [run]
    assert saved_datasets(items) == [dataset]


def test_saved_work_survives_an_export_and_import() -> None:
    items = [save_run(RUN), save_dataset(DATASET)]
    assert parse_export(to_export(items).encode()) == items


def test_a_long_or_empty_name_is_made_to_fit() -> None:
    assert len(save_dataset(replace(DATASET, name="x" * 500)).name) == MAX_NAME_LENGTH
    assert save_dataset(replace(DATASET, name=" ")).name == "Untitled"


@pytest.mark.security
@pytest.mark.parametrize(
    "data", ["[]", "{}", json.dumps({"yaml": 5}), json.dumps({"yaml": "!!python/object:os.system"})]
)
def test_a_damaged_dataset_is_refused(data: str) -> None:
    with pytest.raises(InputError):
        open_dataset(SavedItem("x", "rageval", "Damaged", "2026-01-01", data))
