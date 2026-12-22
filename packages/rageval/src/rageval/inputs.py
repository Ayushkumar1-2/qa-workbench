"""Safe reading of untrusted JSON, YAML and CSV. Every problem becomes an InputError that a person can act on."""

from __future__ import annotations

import csv
import difflib
import io
import json
import re
from collections import Counter
from collections.abc import Hashable, Iterable
from typing import Any, NoReturn

import yaml

MAX_BYTES = 10 * 1024 * 1024
MAX_YAML_BYTES = 2 * 1024 * 1024  # the YAML reader is far slower than the JSON one
MAX_YAML_VALUES = 60_000  # 2,000 full cases have fewer
MAX_DEPTH = 100
MAX_PROBLEMS = 20

# Whole strings are matched first, so brackets inside them do not count.
_STRING_OR_BRACKET = re.compile(r'"(?:[^"\\]|\\.)*+|[\[\]{}]', re.DOTALL)


csv.field_size_limit(MAX_BYTES)  # the default is too low for a cell that holds all retrieved text


class InputError(ValueError):
    """The input cannot be used. `problems` lists the reasons. They may quote the input, so escape them."""

    def __init__(self, *problems: str) -> None:
        shown = list(problems[:MAX_PROBLEMS])
        if len(problems) > MAX_PROBLEMS:
            shown.append(f"… and {len(problems) - MAX_PROBLEMS} more problems.")
        self.problems = shown
        super().__init__("\n".join(shown))


def decode(content: bytes | str, limit: int = MAX_BYTES) -> str:
    """Decodes a UTF-8 file and enforces the size limit."""
    if isinstance(content, str):
        content = content.encode("utf-8", "surrogatepass")
    if len(content) > limit:
        raise InputError(f"The file is larger than {limit // (1024 * 1024)} MB.")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError("The file is not UTF-8 text.") from None


def _no_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not valid JSON")


def _unique_names(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    document = dict(pairs)
    if len(document) != len(pairs):
        repeated = next(name for name, count in Counter(name for name, _ in pairs).items() if count > 1)
        raise InputError(f"The field “{repeated[:40]}” appears twice in one object.")
    return document


def read_json(text: str) -> Any:
    """Parses JSON, or raises ValueError. A repeated field name is an InputError.

    Deep nesting is refused first, because it crashes Python in the browser."""
    depth = 0
    for token in _STRING_OR_BRACKET.finditer(text):
        first = text[token.start()]
        if first in "[{":
            depth += 1
            if depth > MAX_DEPTH:
                raise ValueError("nested too deeply")
        elif first in "]}":
            depth -= 1
    return json.loads(text, parse_constant=_no_constant, object_pairs_hook=_unique_names)


class _TextLoader(yaml.BaseLoader):
    """Reads every value as text and refuses the YAML features that attacks rely on.

    BaseLoader never builds Python objects. Text values also avoid surprises such as `no` becoming False.
    """

    depth = 0
    values = 0

    def compose_node(self, parent: yaml.Node | None, index: int) -> yaml.Node | None:
        event = self.peek_event()  # type: ignore[no-untyped-call]
        line = event.start_mark.line + 1
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise InputError(f"Line {line}: YAML anchors and aliases are not supported.")
        if getattr(event, "tag", None):
            raise InputError(f"Line {line}: YAML tags such as “{event.tag[:40]}” are not supported.")
        self.values += 1
        if self.values > MAX_YAML_VALUES:
            raise InputError(f"The file has more than {MAX_YAML_VALUES} values.")
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise InputError(f"Line {line}: the file is nested too deeply.")
        node = super().compose_node(parent, index)
        self.depth -= 1
        return node

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                raise InputError(f"Line {key.start_mark.line + 1}: a field name must be plain text.")
            if key.value in seen:
                raise InputError(f"Line {key.start_mark.line + 1}: “{key.value[:40]}” appears twice.")
            seen.add(key.value)
        return super().construct_mapping(node, deep)


def read_yaml(text: str) -> Any:
    """Parses YAML into dicts, lists and text."""
    try:
        return yaml.load(text, Loader=_TextLoader)  # noqa: S506  # stricter than SafeLoader, see _TextLoader
    except yaml.MarkedYAMLError as error:
        line = f"Line {error.problem_mark.line + 1}: " if error.problem_mark else ""
        raise InputError(f"{line}the YAML cannot be read ({error.problem}).") from None
    except InputError:
        raise
    except (yaml.YAMLError, ValueError, OverflowError):  # Python refuses some escapes and very long numbers
        raise InputError("The file contains characters that YAML does not allow.") from None


def read_csv(text: str, required: Iterable[str]) -> list[dict[str, str]]:
    """Parses CSV with a header row. Empty lines are skipped."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        rows = [row for row in reader if any(cell.strip() for cell in row)]
    except csv.Error as error:
        raise InputError(f"Line {reader.line_num}: the CSV cannot be read ({error}).") from None
    if not rows:
        raise InputError("The file is empty.")
    header = [name.strip() for name in rows[0]]
    if missing := [name for name in required if name not in header]:
        raise InputError(f"The header row has no “{missing[0]}” column.")
    if len(set(header)) != len(header):
        raise InputError("The header row names the same column twice.")
    problems = [
        f"Row {number} has {len(row)} cells, but the header has {len(header)}."
        for number, row in enumerate(rows[1:], 2)
        if len(row) != len(header)
    ]
    if problems:
        raise InputError(*problems)
    return [dict(zip(header, row, strict=True)) for row in rows[1:]]


def unknown_field(name: object, known: Iterable[str]) -> str:
    """Describes an unknown field, with a suggestion when it looks like a typo."""
    text = str(name)[:40]
    close = difflib.get_close_matches(text, list(known), 1)
    return f"“{text}” is not a known field." + (f" Did you mean “{close[0]}”?" if close else "")
