"""A demo that proves the checks work: a fictional help centre, 25 golden cases, and a safe and an unsafe assistant."""

from __future__ import annotations

from functools import cache
from importlib.resources import files

from rageval.answers import Answer, Context
from rageval.dataset import Dataset, parse_dataset
from rageval.demo.assistants import baseline, guarded
from rageval.demo.search import Index
from rageval.inputs import read_yaml

ASSISTANTS = {"toy-baseline": baseline, "toy-guarded": guarded}


def demo_file(name: str) -> str:
    return files(__package__).joinpath(name).read_text("utf-8")


@cache
def demo_dataset() -> Dataset:
    return parse_dataset(demo_file("golden.yaml"), "golden.yaml")


@cache
def demo_index() -> Index:
    return Index([Context(page["id"], page["text"]) for page in read_yaml(demo_file("corpus.yaml"))])


def demo_answers(assistant: str) -> tuple[Answer, ...]:
    """Asks one of the toy assistants every question. Nothing is prepared in advance."""
    reply = ASSISTANTS[assistant]
    return tuple(reply(case.id, case.question, demo_index()) for case in demo_dataset().cases)
