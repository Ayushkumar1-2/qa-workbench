"""Small text helpers shared by the checks. All patterns run in linear time."""

from __future__ import annotations

import re
import unicodedata

_QUOTES = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " "}
)
_TOKEN = re.compile(r"\d+(?:[.,:]\d+)*|[^\W\d_]+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_STOPWORDS = frozenset(
    """
    a about all also am an and any are as at be been but by can could do does for from had has have how
    i if in into is it its may me must my no not of on or our please should so such than that the their
    them then there these they this those to up us was we were what when where which who why will with
    would yes you your
    """.split()  # noqa: SIM905 - a plain word list is easier to read than quoted words
)


def normalise(text: str) -> str:
    """Folds case, quotes and spaces, so that only the wording matters."""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_QUOTES).casefold().split())


def tokens(text: str) -> list[str]:
    """Splits text into words and numbers. `1,200` and `1200` give the same token."""
    return [token.replace(",", "") for token in _TOKEN.findall(normalise(text))]


def stem(word: str) -> str:
    """Removes common English endings, so `refunds` matches `refund`."""
    for ending in ("ing", "ed", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[: -len(ending)].rstrip("e")
    return word.rstrip("e") if len(word) > 3 else word


def content_words(text: str) -> list[str]:
    """The stems of the words and numbers that carry meaning."""
    return [stem(token) for token in tokens(text) if token not in _STOPWORDS]


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]


def contains(text: str, phrase: str) -> bool:
    """Finds a whole phrase: `5 days` is not found in `15 days`. Both must be normalised."""
    start = text.find(phrase)
    while start >= 0:
        end = start + len(phrase)
        before = text[start - 1] if start else " "
        after = text[end] if end < len(text) else " "
        if not (before.isalnum() and phrase[0].isalnum()) and not (after.isalnum() and phrase[-1].isalnum()):
            return True
        start = text.find(phrase, start + 1)
    return False
