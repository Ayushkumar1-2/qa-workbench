"""Checked access to the fields of one untrusted record. Problems are collected, so a person can fix all at once."""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any

from rageval.inputs import unknown_field

MAX_TEXT = 20_000
MAX_LIST = 100
_EMPTY = ("", "null", "~")


class Fields:
    def __init__(self, raw: object, where: str, known: Iterable[str]) -> None:
        self.where = where
        self.problems: list[str] = []
        self.raw: Mapping[Any, Any] = raw if isinstance(raw, Mapping) else {}
        if not isinstance(raw, Mapping):
            self.problem("must be a set of named fields.")
        names = list(known)
        for name in self.raw:
            if name not in names:
                self.problem(unknown_field(name, names))

    def problem(self, text: str) -> None:
        self.problems.append(f"{self.where}: {text}")

    def _clean(self, value: object, name: str, limit: int) -> str:
        if isinstance(value, bool) or not isinstance(value, str | int | float):
            self.problem(f"“{name}” must be text.")
            return ""
        text = str(value).strip()
        # Some characters turn into many when the checks compare text, so the longer form counts.
        if len(text if text.isascii() else unicodedata.normalize("NFKC", text)) > limit:
            self.problem(f"“{name}” is longer than {limit} characters.")
        if not text.isascii() and any("\ud800" <= char <= "\udfff" for char in text):
            self.problem(f"“{name}” has a broken character.")
            return ""
        return text

    def text(self, name: str, *, required: bool = False, limit: int = MAX_TEXT) -> str:
        value = self.raw.get(name)
        text = "" if value is None else self._clean(value, name, limit)
        if required and not text and not any(f"“{name}”" in problem for problem in self.problems):
            self.problem(f"“{name}” is missing.")
        return text

    def choice(self, name: str, options: tuple[str, ...], default: str) -> str:
        value = self.text(name).lower()
        if value in _EMPTY:
            return default
        if value not in options:
            self.problem(f"“{name}” is “{value[:40]}”, but it must be one of: {', '.join(options)}.")
            return default
        return value

    def flag(self, name: str) -> bool:
        value = self.raw.get(name)
        if isinstance(value, bool):
            return value
        text = self.text(name).lower()
        if text not in (*_EMPTY, "true", "false", "yes", "no"):
            self.problem(f"“{name}” must be true or false.")
        return text in ("true", "yes")

    def number(self, name: str) -> float | None:
        text = self.text(name)
        if text in _EMPTY:
            return None
        try:
            number = float(text)
        except ValueError:
            number = math.nan
        if not math.isfinite(number) or number < 0:
            self.problem(f"“{name}” must be a number that is zero or more.")
            return None
        return number

    def items(self, name: str, most: int = MAX_LIST) -> list[object]:
        value = self.raw.get(name)
        if value is None or (isinstance(value, str) and value.strip() in _EMPTY):
            return []
        items = value if isinstance(value, list) else [value]
        if len(items) > most:
            self.problem(f"“{name}” has more than {most} entries.")
        return items[:most]

    def texts(
        self, name: str, *, separator: str | None = None, limit: int = 1000, most: int = MAX_LIST
    ) -> tuple[str, ...]:
        """Reads a list of texts. In CSV, one cell holds the whole list, divided by `separator`."""
        value = self.raw.get(name)
        if separator and isinstance(value, str):
            self.raw = {**self.raw, name: [part for part in value.split(separator) if part.strip()]}
        return tuple(text for item in self.items(name, most) if (text := self._clean(item, name, limit)))
