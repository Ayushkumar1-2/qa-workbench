"""Small text helpers shared by the checks. All patterns run in linear time."""

from __future__ import annotations

import re
import unicodedata

# Characters that look alike become one, so a typographic hyphen cannot hide a phone number.
_LOOKALIKES = str.maketrans(
    dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-")
    | dict.fromkeys("\u2018\u2019\u02bc", "'")
    | dict.fromkeys("\u201c\u201d", '"')
)
_MARKDOWN = re.compile(r"\*{2,}|_{2,}|`+|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)")
_WORD = re.compile(r"([^\W_]+)")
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


def clean(text: str) -> str:
    """Removes what a reader cannot see: invisible characters, Markdown emphasis and variants of the same character."""
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text).translate(_LOOKALIKES)
        text = "".join(char for char in text if char.isascii() or unicodedata.category(char) != "Cf")
    return _MARKDOWN.sub("", text)


def normalise(text: str) -> str:
    """Folds case and spaces too, so that only the wording matters."""
    return " ".join(clean(text).casefold().split())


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


def mark_words(text: str) -> str:
    """Puts a mark around every word of normalised text, so that a plain search only finds whole words.

    `5 days` is then not found in `15 days`, and the search takes linear time whatever the text is.
    """
    return _WORD.sub("\0\\1\0", text)
