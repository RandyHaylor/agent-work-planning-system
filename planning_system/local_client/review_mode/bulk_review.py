"""BulkReview: one turn asks the per-sentence question of every numbered sentence at once (plus the title). Code
still splits the claim, so every sentence is named; any unsupported sentence fails the review. The same question for
every item (build log #96, #106)."""
from __future__ import annotations

from typing import Optional

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod, verdict_from
from .review_turns import bulk_turn, read_bulk_answer
from .sentence_splitter import SentenceSplitter
from .types import ReviewPacket, Verdict


class BulkReview(ReviewMethod):

    def __init__(self, splitter: Optional[SentenceSplitter] = None):
        self._splitter = splitter or SentenceSplitter()

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        sentences = self._splitter.split(packet.claim_text)
        if not sentences:
            return Verdict(False, "claim has no sentences to review")
        answer = read_bulk_answer(conversation.say(bulk_turn(packet, sentences)), len(sentences))
        return verdict_from(sentences, answer.unsupported, answer.suggested_title)
