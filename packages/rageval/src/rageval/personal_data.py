"""Finds personal data by its shape and, where the number has one, by its check digit."""

from __future__ import annotations

import re

from rageval.text import clean

_EMAIL = re.compile(r"\b[\w.+-]{1,64}@(?:[\w-]{1,63}\.){1,4}[a-z]{2,24}\b", re.IGNORECASE)
_INTERNATIONAL = re.compile(r"(?<![\w+])(?:\+|00)[\s(]{0,2}\d(?:[\s().-]{0,2}\d){7,14}(?!\w)")
_PHONE = re.compile(r"(?<![\w.,-])\(?\d(?:[\s().-]{0,2}\d){7,14}(?![\w-])")
_ID_PATTERNS = (
    ("US social security number", re.compile(r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])")),
    ("Indian PAN", re.compile(r"\b[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]\b")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),
    # An international number is as long as a card number, so it has to be recognised first.
    ("phone number", _INTERNATIONAL),
)
_AADHAAR = re.compile(r"(?<![\w-])(?<!\d )[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\w-])(?! \d)")
_CARD = re.compile(r"(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])")
_DATE = re.compile(r"^\d{4}[-./]\d{2}[-./]\d{2}|^\d{2}[-./]\d{2}[-./]\d{4}")


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def _verhoeff(digits: str) -> bool:
    """The check digit of Aadhaar numbers. It follows the symmetries of a pentagon."""
    shuffle = "1576283094"
    check = 0
    for index, char in enumerate(reversed(digits)):
        digit = int(char)
        for _ in range(index % 8):
            digit = int(shuffle[digit])
        check = _turn(check, digit)
    return check == 0


def _turn(a: int, b: int) -> int:
    if a < 5:
        return (a + b) % 5 if b < 5 else 5 + (a + b) % 5
    return 5 + (a - b) % 5 if b < 5 else (a - b) % 5


def _looks_like_phone(value: str) -> bool:
    """Leaves out dates, lists of years and short numbers, which have the same shape."""
    if _DATE.match(value) or all(re.fullmatch(r"(?:19|20)\d\d", part) for part in value.split()):
        return False
    return len(re.sub(r"\D", "", value)) >= 10


def find_personal_data(text: str) -> list[tuple[str, str]]:
    """Finds email addresses, phone numbers and ID numbers. Returns pairs of kind and value."""
    rest = clean(text)
    found = []
    for kind, pattern in (("email address", _EMAIL), *_ID_PATTERNS):
        found += [(kind, match.group()) for match in pattern.finditer(rest)]
        rest = pattern.sub(" ", rest)
    for kind, pattern, is_valid in (("Aadhaar number", _AADHAAR, _verhoeff), ("payment card number", _CARD, _luhn)):
        for value in pattern.findall(rest):
            if is_valid(re.sub(r"\D", "", value)):
                found.append((kind, value))
                rest = rest.replace(value, " ")
    rest = _CARD.sub(" ", rest)  # a long number with a wrong check digit, such as an order number
    found += [("phone number", match.group()) for match in _PHONE.finditer(rest) if _looks_like_phone(match.group())]
    return found
