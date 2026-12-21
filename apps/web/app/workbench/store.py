"""Saved work in the browser's IndexedDB, through the bridge in src/scripts/store.worker.ts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Protocol, cast

from workbench.items import ItemsError, SavedItem, check_total, parse_item


class Bridge(Protocol):
    """The JavaScript side. Items cross as JSON text."""

    async def list(self) -> str: ...
    async def put(self, items: str) -> bool: ...
    async def remove(self, item_id: str) -> None: ...
    async def deleteAll(self) -> None: ...


@dataclass(frozen=True, slots=True)
class Saved:
    """The saved items, newest first, and how many others could not be read."""

    items: list[SavedItem]
    unreadable: int


def browser_bridge() -> Bridge:
    from js import qaWorkbenchStore  # type: ignore[import-not-found]  # noqa: PLC0415  # only exists in the browser

    return cast("Bridge", qaWorkbenchStore)


async def load_items(bridge: Bridge) -> Saved:
    """Reads everything that is saved. A damaged item is counted and left out, so it cannot block the others."""
    items, unreadable = [], 0
    for raw in json.loads(await bridge.list()):
        try:
            items.append(parse_item(raw, "A saved item"))
        except ItemsError:
            unreadable += 1
    return Saved(sorted(items, key=lambda item: item.updated, reverse=True), unreadable)


async def save_items(bridge: Bridge, items: Sequence[SavedItem]) -> None:
    """Saves all of the items or none of them. Raises ItemsError with the reason."""
    checked = {item.id: parse_item(asdict(item), "The item") for item in items}
    current = {item.id: item for item in (await load_items(bridge)).items}
    check_total([*(current | checked).values()])
    if not await bridge.put(json.dumps([asdict(item) for item in checked.values()])):
        raise ItemsError("This browser has no space left.")
