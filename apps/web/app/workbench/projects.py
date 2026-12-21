"""What rageval saves in the browser: results of a run, and datasets. Saved text is checked again when it is opened."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from rageval.dataset import Dataset, dataset_to_yaml, parse_dataset
from rageval.evaluate import FORMAT as RUN_FORMAT
from rageval.evaluate import Run, parse_run, run_to_json
from rageval.inputs import InputError, read_json
from workbench.items import MAX_NAME_LENGTH, SavedItem

DATASET_FORMAT = "rageval-dataset"


def _item(name: str, data: str, item_id: str | None) -> SavedItem:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return SavedItem(item_id or str(uuid.uuid4()), "rageval", name.strip()[:MAX_NAME_LENGTH] or "Untitled", now, data)


def save_run(run: Run) -> SavedItem:
    return _item(f"{run.name} on {run.dataset}", run_to_json(run), None)


def save_dataset(dataset: Dataset, item_id: str | None = None) -> SavedItem:
    """Pass the id of an earlier save to replace it."""
    document = {"format": DATASET_FORMAT, "version": 1, "yaml": dataset_to_yaml(dataset)}
    return _item(dataset.name, json.dumps(document, ensure_ascii=False), item_id)


def _format(item: SavedItem) -> object:
    document = read_json(item.data)
    return document.get("format") if isinstance(document, dict) else None


def saved_runs(items: list[SavedItem]) -> list[SavedItem]:
    return [item for item in items if item.tool == "rageval" and _format(item) == RUN_FORMAT]


def saved_datasets(items: list[SavedItem]) -> list[SavedItem]:
    return [item for item in items if item.tool == "rageval" and _format(item) == DATASET_FORMAT]


def open_run(item: SavedItem) -> Run:
    return parse_run(item.data)


def open_dataset(item: SavedItem) -> Dataset:
    document = read_json(item.data)
    if not isinstance(document, dict) or not isinstance(document.get("yaml"), str):
        raise InputError("This saved dataset is damaged.")
    return parse_dataset(document["yaml"])
