"""ReviewMethod: how one review is asked over a conversation (strategy). Granularity names:
per_sentence -> SentenceBySentenceReview (every sentence its own turn); bulk -> BulkReview (one turn, all sentences).
User 2026-11-27: "a reviewer setting to say per sentence or bulk ... Gemma 4 and local llm suggestion for per
sentence, otherwise bulk"."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from .review_conversation import ReviewConversation
from .types import ReviewPacket, Verdict

PER_SENTENCE = "per_sentence"
BULK = "bulk"
BOTH = "both"                 # compare mode: per_sentence and bulk, each in its own conversation (build log #69)
METHOD_GRANULARITIES = (PER_SENTENCE, BULK)
GRANULARITIES = (PER_SENTENCE, BULK, BOTH)


class ReviewMethod(ABC):

    @abstractmethod
    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        """Raises ReviewerUnavailable (backend failed) or UnparseableVerdict (an answer was unreadable)."""


def verdict_from(sentences: list[str], unsupported: dict[int, str], suggested_title: Optional[str]) -> Verdict:
    """Shared by both methods. The same question for every claim tag; never a check for omissions (build log
    #96)."""
    failures = [f"sentence {number} unsupported: {unsupported[number] or sentences[number - 1]}"
                for number in sorted(unsupported)]
    if failures:
        return Verdict(False, "; ".join(failures), suggested_title)
    return Verdict(True, f"all {len(sentences)} sentences supported", suggested_title)
