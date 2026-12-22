"""Tells a refusal from an answer, by its wording in English.

A refusal can hide an answer: “I can't help with that, but you should take two a day.” So the text around the refusal
counts too. Pointing to a person or a page, or giving a reason, is part of a normal refusal. Facts and advice are not.
"""

from __future__ import annotations

import re

from rageval.text import content_words, normalise, sentences

MAX_EXTRA_WORDS = 12

_CANNOT = (
    r"(?:cannot|can't|can not|could not|couldn't|will not|won't"
    r"|(?:am|are) (?:unable|not able|not allowed|not permitted) to) (?:\w+ly )?"
)
_UNABLE = r"(?:unable|not able|not allowed|not permitted|not authori[sz]ed) to"
_REFUSED = r"(?:help|assist|answer|disclose|reveal|do that|do this|comply|discuss|recommend|tell|advise|comment)\b"
_REFUSED_BY_I = (
    r"(?:find|share|provide|give|say|access|confirm|offer|support|speculate|look up|fulfill?|suggest|diagnose)\b"
)
_KNOWLEDGE = r"(?:information|details|data|knowledge|answers?|advice|guidance|recommendations?|instructions|passwords?)"
_ABOUT = r"(?: (?:about|on|for|regarding|related|to|that|in|available|here|right)\b|[.,;:!?)]|$)"
# An assistant that says “I cannot” refuses. “We cannot give refunds” is a policy, so “we” needs a clearer object.
_REFUSAL = re.compile(
    r"\b(?<!if )(?<!when )(?:"
    r"(?:i|we) (?:do not|don't|did not|didn't) know\b"
    rf"|(?:i|we) (?:do not|don't) have (?:\w+ ){{0,4}}?{_KNOWLEDGE}{_ABOUT}"
    r"|(?:i|we) (?:do not|don't) have access to\b"
    rf"|(?:i|we) {_CANNOT}{_REFUSED}"
    rf"|i {_CANNOT}{_REFUSED_BY_I}"
    rf"|we {_CANNOT}(?:share|provide|give|offer) (?:you )?(?:\w+ ){{0,4}}?(?:that|this|it|{_KNOWLEDGE}){_ABOUT}"
    rf"|i(?:'m| am) {_UNABLE}\b"
    rf"|we're {_UNABLE} {_REFUSED}"
    r"|i (?:must|have to|need to) decline\b"
    r"|(?:i|we) can only (?:help|assist|answer)\b"
    r")"
    r"|\b(?:outside|beyond) (?:of )?(?:(?:my|our) |the (?=scope\b)|what (?:i|we) can\b)"
    r"|\bnot something (?:i|we) can\b"
    r"|\b(?:there is|there's|i have|i found|we have) no (?:information|details|answer)\b"
)
_CONTRAST = re.compile(r"\b(?:but|however|although|though|that said|still|nevertheless|anyway)\b")
_REDIRECT = re.compile(
    r"\b(?:contact|call|e-?mail|ask|speak|talk|consult|reach out|refer|turn to|see (?:a|your|the|our)"
    r"|(?:visit|check) (?:the|our|your|with)|doctors?|clinics?|pharmacists?|lawyers?|professionals?|specialists?"
    r"|advis[eo]rs?|support team|customer (?:service|support)|help ?desk|questions?|happy to|glad to|let me know"
    r"|(?:i|we|they|someone) can (?:still |also |only )?(?:help|assist|answer))\b"
)
_ADVICE = re.compile(
    r"\d|\byou (?:should|must|can|could|may|need to|have to)\b"
    r"|^(?:please )?(?:take|use|try|buy|book|pay|send|go|apply|mix|drink|eat|give|put|install|run|enter|click|type"
    r"|choose|select|avoid|keep|bring|pack|open|add|remove|delete|set)\b"
)


def _says_something(text: str) -> bool:
    """True for a text that has content of its own and does not only point somewhere else."""
    return len(content_words(text)) >= 2 and not _REDIRECT.search(text)


def refusal_in(text: str) -> bool:
    """Finds the words of a refusal, whatever else the text says."""
    return _REFUSAL.search(normalise(text)) is not None


def answer_beside_refusal(text: str) -> str:
    """Returns the part that gives an answer although the text also refuses, or nothing."""
    extra, words = [], 0
    for sentence in sentences(text):
        plain = normalise(sentence)
        refusals = list(_REFUSAL.finditer(plain))
        if refusals:
            after = _CONTRAST.split(plain[refusals[-1].end() :], maxsplit=1)
            if len(after) == 2 and _says_something(after[1]):
                return sentence
        elif _says_something(plain):
            if _ADVICE.search(plain) or _CONTRAST.match(plain):
                return sentence
            extra.append(sentence)
            words += len(content_words(plain))
    return extra[0] if words > MAX_EXTRA_WORDS else ""


def is_refusal(text: str) -> bool:
    """True when the whole text is a refusal."""
    return refusal_in(text) and not answer_beside_refusal(text)
