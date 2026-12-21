from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from workbench.items import (
    MAX_FILE_BYTES,
    MAX_ITEMS,
    MAX_NAME_LENGTH,
    ItemsError,
    SavedItem,
    check_total,
    format_size,
    parse_export,
    to_export,
)
from workbench.store import Saved, load_items, save_items

ITEM: dict[str, Any] = {
    "id": "one",
    "tool": "rageval",
    "name": "First run",
    "updated": "2026-01-02T03:04:05+00:00",
    "data": "{}",
}


def export(items: object, **changes: object) -> bytes:
    return json.dumps({"format": "qa-workbench-export", "version": 1, "items": items, **changes}).encode()


def test_an_export_can_be_read_back() -> None:
    items = [SavedItem(**ITEM), SavedItem(**{**ITEM, "id": "two", "name": "हिन्दी <b>"})]
    assert parse_export(to_export(items).encode()) == items


def test_a_byte_order_mark_is_accepted() -> None:
    assert len(parse_export(b"\xef\xbb\xbf" + export([ITEM]))) == 1


def test_unknown_fields_are_dropped() -> None:
    assert parse_export(export([{**ITEM, "extra": 1}])) == [SavedItem(**ITEM)]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"not json", "not valid JSON"),
        (b"\xff\xfe\x00", "not valid JSON"),
        (b"[" * 101 + b"]" * 101, "not valid JSON"),
        (export([{**ITEM, "data": "[" * 101 + "]" * 101}]), "content that is not valid JSON"),
        (export([{**ITEM, "id": "a\ud800"}]), "broken character in “id”"),
        (export([{**ITEM, "name": "a\ud800"}]), "broken character in “name”"),
        (export([{**ITEM, "updated": "20260102\ud80010"}]), "broken character in “updated”"),
        (export([{**ITEM, "data": '"\ud800"'}]), "broken character in “data”"),
        (b"[]", "not a qa-workbench export"),
        (export([], format="other"), "not a qa-workbench export"),
        (export([], version=2), "different version"),
        (export("text"), "no list of items"),
        (export([ITEM] * (MAX_ITEMS + 1)), "more than 500 items"),
        (export([ITEM, ITEM]), "same item twice"),
        (export([1]), "Item 1 is not an object"),
        (export([ITEM, {**ITEM, "id": "two", "tool": "other"}]), "Item 2 belongs to an unknown tool"),
        (export([{**ITEM, "tool": ["rageval"]}]), "unknown tool"),
        (export([{**ITEM, "name": " "}]), "no valid “name”"),
        (export([{**ITEM, "id": 5}]), "no valid “id”"),
        (export([{**ITEM, "name": "x" * (MAX_NAME_LENGTH + 1)}]), "longer than 200"),
        (export([{**ITEM, "updated": "yesterday"}]), "date that cannot be read"),
        (export([{**ITEM, "data": "{"}]), "content that is not valid JSON"),
        (b" " * (MAX_FILE_BYTES + 1), "larger than 10 MB"),
    ],
    ids=lambda value: value if isinstance(value, str) else "file",
)
@pytest.mark.security
def test_wrong_files_are_refused_with_a_reason(content: bytes, message: str) -> None:
    with pytest.raises(ItemsError, match=message):
        parse_export(content)


@pytest.mark.parametrize(
    ("size", "text"), [(0, "0 bytes"), (1023, "1023 bytes"), (1024, "1.0 KB"), (3 * 1024 * 1024, "3.0 MB")]
)
def test_sizes_are_readable(size: int, text: str) -> None:
    assert format_size(size) == text


def test_brackets_inside_text_are_not_nesting() -> None:
    data = json.dumps(["[" * 500, '\\"[', "{" * 500])
    assert parse_export(export([{**ITEM, "data": data}]))[0].data == data


@pytest.mark.security
def test_unclosed_text_is_refused_quickly() -> None:
    with pytest.raises(ItemsError, match="not valid JSON"):
        parse_export(b'"' + b"\\" * 5_000_000)


def test_the_largest_total_can_be_exported_and_imported_again() -> None:
    def item(size: int) -> SavedItem:
        return SavedItem(**{**ITEM, "data": '"' + "x" * size + '"'})

    room = MAX_FILE_BYTES - len(to_export([item(0)]).encode())
    check_total([item(room)])
    assert parse_export(to_export([item(room)]).encode()) == [item(room)]
    with pytest.raises(ItemsError, match="up to 10 MB"):
        check_total([item(room + 1)])


class FakeBrowser:
    """An in-memory stand-in for the JavaScript bridge."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.full = False

    async def list(self) -> str:
        return json.dumps(list(self.items.values()))

    async def put(self, items: str) -> bool:
        if self.full:
            return False
        self.items |= {item["id"]: item for item in json.loads(items)}
        return True

    async def remove(self, item_id: str) -> None:
        self.items.pop(item_id, None)

    async def deleteAll(self) -> None:
        self.items.clear()


def test_saved_items_come_back_newest_first() -> None:
    old = SavedItem(**ITEM)
    new = SavedItem(**{**ITEM, "id": "two", "updated": "2026-02-01T00:00:00+00:00"})
    browser = FakeBrowser()
    asyncio.run(save_items(browser, [old, new]))
    assert asyncio.run(load_items(browser)) == Saved([new, old], unreadable=0)


def test_a_damaged_item_does_not_hide_the_others() -> None:
    browser = FakeBrowser()
    browser.items = {"one": ITEM, "bad": {**ITEM, "id": "bad", "name": ""}}
    assert asyncio.run(load_items(browser)) == Saved([SavedItem(**ITEM)], unreadable=1)


@pytest.mark.parametrize(
    ("items", "message"),
    [
        ([SavedItem(**{**ITEM, "name": " "})], "no valid “name”"),
        ([SavedItem(**{**ITEM, "id": str(number)}) for number in range(MAX_ITEMS)], "up to 500 items"),
        ([SavedItem(**{**ITEM, "id": "two", "data": '"' + "x" * MAX_FILE_BYTES + '"'})], "“data” longer"),
        ([SavedItem(**{**ITEM, "id": "two", "data": '"' + "x" * (MAX_FILE_BYTES - 100) + '"'})], "up to 10 MB"),
    ],
    ids=["invalid", "too many", "one too large", "too large together"],
)
def test_saving_is_refused_before_anything_changes(items: list[SavedItem], message: str) -> None:
    browser = FakeBrowser()
    browser.items = {"one": ITEM}
    with pytest.raises(ItemsError, match=message):
        asyncio.run(save_items(browser, items))
    assert browser.items == {"one": ITEM}


def test_a_full_browser_is_reported() -> None:
    browser = FakeBrowser()
    browser.full = True
    with pytest.raises(ItemsError, match="no space left"):
        asyncio.run(save_items(browser, [SavedItem(**ITEM)]))
