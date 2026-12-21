"""Saved items and the export file format. Imported files are untrusted, so every field is checked."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal, get_args

FORMAT = "qa-workbench-export"
VERSION = 1
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ITEMS = 500
MAX_NAME_LENGTH = 200
MAX_ID_LENGTH = 100
MAX_DEPTH = 100

# Whole strings are matched first, so brackets inside them do not count.
_STRING_OR_BRACKET = re.compile(r'"(?:[^"\\]|\\.)*+|[\[\]{}]', re.DOTALL)

Tool = Literal["rageval", "relcert"]
TOOLS: tuple[Tool, ...] = get_args(Tool)


class ItemsError(ValueError):
    """The items cannot be read or saved. The message is written for the user and never quotes the input."""


@dataclass(frozen=True, slots=True)
class SavedItem:
    """One piece of saved work. `data` is JSON text that only the owning tool understands."""

    id: str
    tool: Tool
    name: str
    updated: str
    data: str

    @property
    def size(self) -> int:
        return len(self.data.encode())


def _read_json(text: str) -> Any:
    """Parses JSON, or raises ValueError. Deep nesting is refused first, because it crashes Python in the browser."""
    depth = 0
    for token in _STRING_OR_BRACKET.finditer(text):
        first = text[token.start()]
        if first in "[{":
            depth += 1
            if depth > MAX_DEPTH:
                raise ValueError("nested too deeply")
        elif first in "]}":
            depth -= 1
    return json.loads(text)


def _text(raw: dict[str, Any], field: str, limit: int, where: str) -> str:
    value = raw.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ItemsError(f"{where} has no valid “{field}”.")
    if len(value) > limit:
        raise ItemsError(f"{where} has a “{field}” longer than {limit} characters.")
    if not value.isascii():
        try:
            value.encode()
        except UnicodeEncodeError:
            raise ItemsError(f"{where} has a broken character in “{field}”.") from None
    return value


def parse_item(raw: object, where: str) -> SavedItem:
    """Checks one untrusted item and copies only the known fields."""
    if not isinstance(raw, dict):
        raise ItemsError(f"{where} is not an object.")
    tool = next((known for known in TOOLS if known == raw.get("tool")), None)
    if tool is None:
        raise ItemsError(f"{where} belongs to an unknown tool.")
    updated = _text(raw, "updated", 40, where)
    try:
        datetime.fromisoformat(updated)
    except ValueError:
        raise ItemsError(f"{where} has a date that cannot be read.") from None
    data = _text(raw, "data", MAX_FILE_BYTES, where)
    try:
        _read_json(data)
    except ValueError:
        raise ItemsError(f"{where} has content that is not valid JSON.") from None
    return SavedItem(
        id=_text(raw, "id", MAX_ID_LENGTH, where),
        tool=tool,
        name=_text(raw, "name", MAX_NAME_LENGTH, where),
        updated=updated,
        data=data,
    )


def parse_export(content: bytes) -> list[SavedItem]:
    """Reads an export file, or raises ItemsError without importing anything."""
    if len(content) > MAX_FILE_BYTES:
        raise ItemsError("The file is larger than 10 MB.")
    try:
        document = _read_json(content.decode("utf-8-sig"))
    except ValueError:
        raise ItemsError("The file is not valid JSON.") from None
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ItemsError("This is not a qa-workbench export. Choose a file that you exported from this page.")
    if document.get("version") != VERSION:
        raise ItemsError("The file comes from a different version of qa-workbench.")
    items = document.get("items")
    if not isinstance(items, list):
        raise ItemsError("The file has no list of items.")
    if len(items) > MAX_ITEMS:
        raise ItemsError(f"The file has more than {MAX_ITEMS} items.")
    parsed = [parse_item(raw, f"Item {number}") for number, raw in enumerate(items, 1)]
    if len({item.id for item in parsed}) != len(parsed):
        raise ItemsError("The file contains the same item twice.")
    return parsed


def to_export(items: Sequence[SavedItem]) -> str:
    """Writes the export file. parse_export can read it back if the items pass check_total."""
    document = {
        "format": FORMAT,
        "version": VERSION,
        "exported": datetime.now(UTC).isoformat(timespec="seconds"),
        "items": [asdict(item) for item in items],
    }
    return json.dumps(document, indent=2, ensure_ascii=False)


def check_total(items: Sequence[SavedItem]) -> None:
    """Refuses more saved work than one export file can hold, so an export can always be imported again."""
    if len(items) > MAX_ITEMS:
        raise ItemsError(f"This browser can keep up to {MAX_ITEMS} items. Delete some first.")
    if len(to_export(items).encode()) > MAX_FILE_BYTES:
        raise ItemsError("All saved work together can be up to 10 MB. Delete some first.")


def format_size(size: int) -> str:
    """Shows a size the way people read it: 812 bytes, 2.0 KB, 3.4 MB."""
    if size < 1024:
        return f"{size} bytes"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"
