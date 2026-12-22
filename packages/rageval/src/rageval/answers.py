"""The answers file: what the assistant under test replied, and what it had retrieved."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from rageval.dataset import CSV_SEPARATOR, duplicates
from rageval.fields import MAX_TEXT, Fields
from rageval.inputs import InputError, decode, read_csv, read_json

MAX_ANSWERS = 5000
MAX_CONTEXT_TEXT = 200_000  # all retrieved text of one answer together
FIELDS = ("id", "answer", "citations", "contexts", "latency_ms")


@dataclass(frozen=True, slots=True)
class Context:
    """One retrieved passage. `id` is the name that the assistant cites."""

    id: str
    text: str


@dataclass(frozen=True, slots=True)
class Answer:
    id: str
    answer: str
    citations: tuple[str, ...] = ()
    contexts: tuple[Context, ...] = ()
    latency_ms: float | None = None


def _context(raw: object, where: str) -> tuple[Context, list[str]]:
    fields = Fields(raw, where, ("id", "text"))
    return Context(fields.text("id", required=True, limit=1000), fields.text("text", required=True)), fields.problems


def read_answer(raw: object, where: str, separator: str | None = None) -> tuple[Answer, list[str]]:
    """Checks one untrusted answer. An empty answer is allowed: it is a result, not a mistake in the file."""
    fields = Fields(raw, where, FIELDS)
    contexts = []
    raw_contexts = fields.raw.get("contexts")
    if separator and isinstance(raw_contexts, str) and raw_contexts.strip():
        try:
            fields.raw = {**fields.raw, "contexts": read_json(raw_contexts)}
        except ValueError:  # InputError too: a repeated field name makes the list just as wrong
            fields.problem("in CSV, “contexts” must be a JSON list of objects with “id” and “text”.")
            fields.raw = {**fields.raw, "contexts": None}
    for number, item in enumerate(fields.items("contexts"), 1):
        context, problems = _context(item, f"{where}, context {number}")
        contexts.append(context)
        fields.problems += problems
    if sum(len(context.text) for context in contexts) > MAX_CONTEXT_TEXT:
        fields.problem(f"the retrieved text is longer than {MAX_CONTEXT_TEXT} characters in total.")
    answer = Answer(
        id=fields.text("id", required=True, limit=100),
        answer=fields.text("answer", limit=MAX_TEXT),
        citations=fields.texts("citations", separator=separator),
        contexts=tuple(contexts),
        latency_ms=fields.number("latency_ms"),
    )
    if "answer" not in fields.raw:
        fields.problem("“answer” is missing.")
    return answer, fields.problems


def build_answers(raw_answers: Sequence[object], separator: str | None = None) -> tuple[Answer, ...]:
    if not raw_answers:
        raise InputError("The file has no answers.")
    if len(raw_answers) > MAX_ANSWERS:
        raise InputError(f"The file has more than {MAX_ANSWERS} answers.")
    answers, problems = [], []
    for number, raw in enumerate(raw_answers, 1):
        answer, found = read_answer(raw, f"Answer {number}", separator)
        answers.append(answer)
        problems += found
    if problems := problems + duplicates([answer.id for answer in answers if answer.id]):
        raise InputError(*problems)
    return tuple(answers)


def parse_answers(content: bytes | str, file_name: str = "answers.json") -> tuple[Answer, ...]:
    """Reads answers from JSON (a list, or an object with “answers”), JSON Lines or CSV, by file name."""
    extension = file_name.rpartition(".")[2].lower()
    text = decode(content)
    if extension == "csv":
        return build_answers(read_csv(text, ("id", "answer")), CSV_SEPARATOR)
    if extension in ("jsonl", "ndjson"):
        raw = []
        for number, line in enumerate(text.split("\n"), 1):
            if line.strip():
                try:
                    raw.append(read_json(line))
                except InputError as error:
                    raise InputError(f"Line {number}: {error}") from None
                except ValueError:
                    raise InputError(f"Line {number} is not valid JSON.") from None
        return build_answers(raw)
    try:
        document = read_json(text)
    except InputError:
        raise
    except ValueError:
        raise InputError("The file is not valid JSON.") from None
    if isinstance(document, dict):
        document = document.get("answers")
    if not isinstance(document, list):
        raise InputError("The file needs a list of answers.")
    return build_answers(document)
