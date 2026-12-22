"""BM25, the classic keyword search, in plain Python."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from rageval.answers import Context
from rageval.text import content_words

K1 = 1.5
B = 0.75


@dataclass(frozen=True, slots=True)
class Hit:
    context: Context
    score: float
    coverage: float  # the share of the question's words that the passage contains


class Index:
    def __init__(self, contexts: Sequence[Context]) -> None:
        self.contexts = contexts
        self._counts = [Counter(content_words(context.text)) for context in contexts]
        self._lengths = [count.total() for count in self._counts]
        self._average = sum(self._lengths) / len(contexts) if contexts else 0.0
        self._documents = Counter(word for count in self._counts for word in count)

    def _weight(self, word: str) -> float:
        found = self._documents[word]
        return math.log(1 + (len(self.contexts) - found + 0.5) / (found + 0.5))

    def search(self, question: str, limit: int = 3) -> list[Hit]:
        """Returns the best passages, best first. Passages that share no word with the question are left out."""
        words = set(content_words(question))
        hits = []
        for context, counts, length in zip(self.contexts, self._counts, self._lengths, strict=True):
            if not (shared := [word for word in words if word in counts]):
                continue
            penalty = K1 * (1 - B + B * length / self._average)
            score = sum(self._weight(word) * counts[word] * (K1 + 1) / (counts[word] + penalty) for word in shared)
            hits.append(Hit(context, score, len(shared) / len(words)))
        return sorted(hits, key=lambda hit: (-hit.score, hit.context.id))[:limit]
