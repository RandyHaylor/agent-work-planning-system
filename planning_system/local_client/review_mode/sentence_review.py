"""SentenceBySentenceReview: runs one review as a conversation and builds the verdict.
Every sentence is asked; any "yes" (unsupported claim) fails the review, naming the sentence. A sentence that passes
is then asked, one yes/no turn per relied-on claim, whether it contradicts that claim, stopping at the first "yes",
which fails it (build log #137; user 2026-11-30: "both as yes/no chains IF the serial/local mode is set in profile").
The same turns for every item (build log #96, #106)."""
from __future__ import annotations

from typing import Optional

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod, verdict_from
from .review_turns import (contradiction_turn, opening_turn, read_sentence_answer, read_title_answer, read_yes_no,
                           sentence_turn, title_turn, wording)
from .sentence_splitter import SentenceSplitter
from .types import ReviewPacket, Verdict


class SentenceBySentenceReview(ReviewMethod):

    def __init__(self, splitter: Optional[SentenceSplitter] = None):
        self._splitter = splitter or SentenceSplitter()

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        sentences = self._splitter.split(packet.claim_text)
        if not sentences:
            return Verdict(False, "claim has no sentences to review")
        conversation.say(opening_turn(packet))
        unsupported = {}
        for number, sentence in enumerate(sentences, start=1):
            problem = self._problem(packet, conversation, number, len(sentences), sentence)
            if problem is not None:
                unsupported[number] = problem
        suggested_title = read_title_answer(conversation.say(title_turn(packet.node_title)))
        return verdict_from(sentences, unsupported, suggested_title)

    @staticmethod
    def _problem(packet: ReviewPacket, conversation: ReviewConversation, number: int, total: int,
                 sentence: str) -> Optional[str]:
        """None when the sentence is supported and contradicts no relied-on claim, else the reason."""
        question = wording(packet).question
        support = read_sentence_answer(conversation.say(sentence_turn(number, total, sentence, question)))
        if support.unsupported_claim:
            return support.reason
        for claim in packet.relies_on:
            contradiction = read_yes_no(conversation.say(contradiction_turn(sentence, claim)))
            if contradiction.yes:
                return f"contradicts {claim}" + (f": {contradiction.reason}" if contradiction.reason else "")
        return None
