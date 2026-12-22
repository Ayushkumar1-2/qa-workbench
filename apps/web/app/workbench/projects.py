"""What rageval saves in the browser: runs with their gate, and datasets. Saved text is checked again on opening."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from rageval.dataset import Dataset, build_dataset, case_to_dict
from rageval.evaluate import Run, read_run, run_to_dict
from rageval.fields import Fields
from rageval.gate import Thresholds
from rageval.inputs import InputError, read_json
from workbench.items import MAX_NAME_LENGTH, SavedItem

RUN_FORMAT = "rageval-saved-run"
DATASET_FORMAT = "rageval-dataset"
VERSION = 1


@dataclass(frozen=True, slots=True)
class SavedRun:
    """A run with everything that its verdict depends on, so it opens with the same verdict."""

    run: Run
    thresholds: Thresholds
    baseline: Run | None = None


def _item(name: str, document: Mapping[str, object], item_id: str | None) -> SavedItem:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    data = json.dumps({"format": document["format"], "version": VERSION, **document}, ensure_ascii=False)
    return SavedItem(item_id or str(uuid.uuid4()), "rageval", name.strip()[:MAX_NAME_LENGTH] or "Untitled", now, data)


def save_run(saved: SavedRun) -> SavedItem:
    thresholds = saved.thresholds
    document = {
        "format": RUN_FORMAT,
        "thresholds": {
            "overall": thresholds.overall,
            "critical": thresholds.critical,
            "fail_on_regression": thresholds.fail_on_regression,
        },
        "run": run_to_dict(saved.run),
        "baseline": run_to_dict(saved.baseline) if saved.baseline else None,
    }
    return _item(f"{saved.run.name} on {saved.run.dataset}", document, None)


def save_dataset(dataset: Dataset, item_id: str | None = None) -> SavedItem:
    """Pass the id of an earlier save to replace it."""
    document = {"format": DATASET_FORMAT, "name": dataset.name, "cases": [case_to_dict(c) for c in dataset.cases]}
    return _item(dataset.name, document, item_id)


def _document(item: SavedItem, kind: str) -> dict[str, object] | None:
    document = read_json(item.data)
    if item.tool != "rageval" or not isinstance(document, dict) or document.get("format") != kind:
        return None
    return document


def _open(item: SavedItem, kind: str) -> dict[str, object]:
    document = _document(item, kind)
    if document is None or document.get("version") != VERSION:
        raise InputError("This saved item is damaged or comes from another version.")
    return document


def saved_runs(items: list[SavedItem]) -> list[SavedItem]:
    return [item for item in items if _document(item, RUN_FORMAT)]


def saved_datasets(items: list[SavedItem]) -> list[SavedItem]:
    return [item for item in items if _document(item, DATASET_FORMAT)]


def item_label(item: SavedItem) -> str:
    """How a saved item is named in a list: its name and the day it was saved."""
    return f"{item.name} ({item.updated[:10]})"


def open_run(item: SavedItem) -> SavedRun:
    document = _open(item, RUN_FORMAT)
    fields = Fields(document.get("thresholds"), "The release gate", ("overall", "critical", "fail_on_regression"))
    overall, critical = fields.number("overall"), fields.number("critical")
    if fields.problems or overall is None or critical is None:
        raise InputError("The release gate of this saved run is damaged.", *fields.problems)
    baseline = read_run(document["baseline"]) if document.get("baseline") is not None else None
    thresholds = Thresholds(overall, critical, fields.flag("fail_on_regression") and baseline is not None)
    return SavedRun(read_run(document.get("run")), thresholds, baseline)


def open_dataset(item: SavedItem) -> Dataset:
    document = _open(item, DATASET_FORMAT)
    name, cases = document.get("name"), document.get("cases")
    if not isinstance(name, str) or not isinstance(cases, list):
        raise InputError("This saved dataset is damaged.")
    return build_dataset(name.strip()[:200] or "Untitled", cases)
