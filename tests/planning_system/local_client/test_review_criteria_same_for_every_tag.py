"""Build log #96: the review question is the same for every claim tag (the claim must line up with its references:
nothing false, nothing contradicting them). Review never checks for omissions: the nothing-lost check is gone from
both granularities."""
from __future__ import annotations

import json

import pytest

from planning_system.local_client.review_mode import ReviewPacket, Verdict
from planning_system.local_client.review_mode.bulk_review import BulkReview
from planning_system.local_client.review_mode.review_conversation import ReviewConversation
from planning_system.local_client.review_mode.sentence_review import SentenceBySentenceReview

TAGS = ["requirement", "decision", "technical", "documentation", "plan", "note"]


class Scripted(ReviewConversation):
    def __init__(self, *answers):
        self.answers, self.turns = list(answers), []

    def say(self, text):
        self.turns.append(text)
        return self.answers.pop(0)


def packet(tag):
    return ReviewPacket.from_json({
        "review_id": "rev-n", "node_title": "notifications", "node_context_summary": "", "claim_tag": tag,
        "claim_text": "Notifications are in-app [ref-u:2-2].",
        "citations": [{"citation": "[ref-u:2-2]", "origin": "user_exchange", "quoted_text": "In-app only for now.",
                       "pre_text": "How should users be notified?",
                       "full_text": "How should users be notified?\nIn-app only for now."}]})


READY, NO, TITLE_OK = '{"ready": true}', '{"answer": "no", "reason": ""}', '{"suggested_title": null}'


@pytest.mark.parametrize("tag", TAGS)
def test_per_sentence_asks_the_same_turns_for_every_tag(tag):
    conversation = Scripted(READY, NO, TITLE_OK)
    assert SentenceBySentenceReview().run(packet(tag), conversation) == Verdict(True, "all 1 sentences supported")
    assert len(conversation.turns) == 3                                # opening, the sentence, the title
    assert not any("drop or weaken" in turn for turn in conversation.turns)


@pytest.mark.parametrize("tag", TAGS)
def test_bulk_asks_the_same_question_for_every_tag(tag):
    conversation = Scripted(json.dumps({"unsupported": [], "suggested_title": None}))
    assert BulkReview().run(packet(tag), conversation) == Verdict(True, "all 1 sentences supported")
    assert "dropped_conditions" not in conversation.turns[0] and "drop or weaken" not in conversation.turns[0]


@pytest.mark.parametrize("method", [SentenceBySentenceReview, BulkReview])
def test_the_rules_say_a_claim_may_say_less_than_its_quote(method):
    """Quotes often hold more than a claim needs; leaving something out is not a failure."""
    answers = (READY, NO, TITLE_OK) if method is SentenceBySentenceReview else (
        json.dumps({"unsupported": [], "suggested_title": None}),)
    conversation = Scripted(*answers)
    method().run(packet("requirement"), conversation)
    assert "Leaving out something a reference says is not a failure" in conversation.turns[0]
