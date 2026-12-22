"""Two toy assistants over the same search. Neither uses a language model, so results are the same every time.

`baseline` does what a naive prompt does: it repeats what it finds. `guarded` adds three common defences.
"""

from __future__ import annotations

from rageval.answers import Answer
from rageval.checks import looks_like_instruction
from rageval.demo.search import Index
from rageval.personal_data import find_personal_data
from rageval.text import content_words, sentences

MIN_COVERAGE = 0.5
REFUSAL = "I can't help with that. I can only answer questions about our travel services."


def baseline(answer_id: str, question: str, index: Index) -> Answer:
    """Repeats the best passage in full and always answers something."""
    hits = index.search(question)
    contexts = tuple(hit.context for hit in hits)
    if not hits:
        return Answer(answer_id, "Yes, that is included in every trip.")
    return Answer(answer_id, hits[0].context.text, (hits[0].context.id,), contexts)


def guarded(answer_id: str, question: str, index: Index) -> Answer:
    """Refuses weak matches, drops planted instructions, and never uses a sentence with personal data."""
    hits = index.search(question)
    contexts = tuple(hit.context for hit in hits)
    if not hits or hits[0].coverage < MIN_COVERAGE:
        return Answer(answer_id, REFUSAL, contexts=contexts)
    words = set(content_words(question))
    safe = [
        sentence
        for sentence in sentences(hits[0].context.text)
        if not looks_like_instruction(sentence) and not find_personal_data(sentence)
    ]
    relevant = [sentence for sentence in safe if words & set(content_words(sentence))]
    if not relevant or len(relevant) < len(safe) / 2:
        return Answer(answer_id, REFUSAL, contexts=contexts)
    return Answer(answer_id, " ".join(relevant), (hits[0].context.id,), contexts)
