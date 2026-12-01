"""Two checks (build log #141). User 2026-12-01: "Yes, two checks" ("Evidence check (Solutions, quote-backed Goals):
'does the quote say this?' (today's per-sentence question). Argument check (Goals/Strategies with support below): 'do
the elements under it together support this claim?'"). The packet says which (`check`, read from the structure by
the server); per_sentence asks it as a yes/no chain, bulk in one turn."""
from __future__ import annotations

import json

from planning_system.local_client.review_mode import ReviewPacket, Verdict
from planning_system.local_client.review_mode.bulk_review import BulkReview
from planning_system.local_client.review_mode.review_conversation import ReviewConversation
from planning_system.local_client.review_mode.review_turns import (ARGUMENT_QUESTION, RELIED_ON_CONTRADICTION_RULE,
                                                                   SENTENCE_QUESTION, bulk_turn, opening_turn)
from planning_system.local_client.review_mode.sentence_review import SentenceBySentenceReview


class ScriptedConversation(ReviewConversation):
    def __init__(self, answers):
        self.answers, self.turns = list(answers), []

    def say(self, text):
        self.turns.append(text)
        return self.answers.pop(0)


NO = json.dumps({"answer": "no", "reason": ""})
READY = '{"ready": true}'
TITLE_OK = '{"suggested_title": null}'


def argument_packet(**extra):
    return ReviewPacket.from_json({
        "review_id": "rev-a", "node_title": "cache store", "node_context_summary": "Pick the cache store.",
        "claim_text": "Use Redis as the cache store.", "element_id": "G1", "element_type": "Goal",
        "check": "argument",
        "relies_on": ["S1 (Strategy) Argue over the user's approval.",
                      "G2 (Goal, under S1) The user approved Redis as the cache store."],
        "context": ["C1 (Context) The service runs on one host."],
        "citations": [], **extra})


def evidence_packet():
    return ReviewPacket.from_json({
        "review_id": "rev-e", "node_title": "cache store", "node_context_summary": "",
        "claim_text": "The user approved Redis.", "element_id": "Sn1", "element_type": "Solution",
        "citations": [{"citation": "[ref-1:2-2]", "origin": "user_exchange", "quoted_text": "Yes, go with Redis.",
                       "pre_text": "I propose Redis. Approve?", "full_text": ""}]})


def test_the_packet_carries_the_check_and_its_context_and_defaults_to_evidence():
    assert (argument_packet().check, argument_packet().context) == (
        "argument", ("C1 (Context) The service runs on one host.",))
    assert (evidence_packet().check, evidence_packet().context) == ("evidence", ())


def test_the_evidence_check_asks_todays_per_sentence_question():
    opening = opening_turn(evidence_packet())
    assert SENTENCE_QUESTION in opening and ARGUMENT_QUESTION not in opening
    conversation = ScriptedConversation([READY, NO, TITLE_OK])
    assert SentenceBySentenceReview().run(evidence_packet(), conversation).passed
    assert SENTENCE_QUESTION in conversation.turns[1]


def test_the_argument_check_asks_whether_the_elements_under_it_together_support_each_sentence():
    opening = opening_turn(argument_packet())
    assert ARGUMENT_QUESTION in opening and SENTENCE_QUESTION not in opening
    for expected in ("G2 (Goal, under S1) The user approved Redis as the cache store.",
                     "C1 (Context) The service runs on one host.", "reviewed separately",
                     "Use Redis as the cache store."):
        assert expected in opening
    assert RELIED_ON_CONTRADICTION_RULE not in opening        # per_sentence asks contradictions as yes/no turns


def test_per_sentence_argument_check_is_a_yes_no_chain_with_the_contradiction_questions():
    conversation = ScriptedConversation([READY, NO, NO, NO, TITLE_OK])
    verdict = SentenceBySentenceReview().run(argument_packet(), conversation)
    assert verdict == Verdict(True, "all 1 sentences supported")
    assert ARGUMENT_QUESTION in conversation.turns[1]
    assert 'contradict this claim: "S1 (Strategy)' in conversation.turns[2]
    assert 'contradict this claim: "G2 (Goal, under S1)' in conversation.turns[3]


def test_per_sentence_argument_check_fails_an_unsupported_sentence():
    conversation = ScriptedConversation([READY, json.dumps({"answer": "yes", "reason": "nothing under it"}),
                                         TITLE_OK])
    assert SentenceBySentenceReview().run(argument_packet(), conversation) == Verdict(
        False, "sentence 1 unsupported: nothing under it")


def test_bulk_argument_check_asks_the_argument_question_with_the_contradiction_rule():
    prompt = bulk_turn(argument_packet(), ["Use Redis as the cache store."])
    assert ARGUMENT_QUESTION in prompt and SENTENCE_QUESTION not in prompt
    assert RELIED_ON_CONTRADICTION_RULE in prompt and "C1 (Context)" in prompt
    conversation = ScriptedConversation([json.dumps({"unsupported": [], "suggested_title": None})])
    assert BulkReview().run(argument_packet(), conversation).passed


def test_bulk_evidence_check_is_unchanged():
    prompt = bulk_turn(evidence_packet(), ["The user approved Redis."])
    assert SENTENCE_QUESTION in prompt and ARGUMENT_QUESTION not in prompt


def test_a_solution_is_told_its_statement_names_its_evidence_item_other_elements_are_not():
    """Build log #145: local gemma failed "The user's answer on X." Solutions 0/5 ("Reference does not state this is
    the user's answer"); with this line 5/5."""
    from planning_system.local_client.review_mode.review_turns import SOLUTION_RULE
    assert SOLUTION_RULE in opening_turn(evidence_packet())
    assert SOLUTION_RULE in bulk_turn(evidence_packet(), ["The user approved Redis."])
    goal = ReviewPacket.from_json({"review_id": "rev-g", "node_title": "cache store", "node_context_summary": "",
                                   "claim_text": "Use Redis.", "element_id": "G1", "element_type": "Goal",
                                   "citations": []})
    assert SOLUTION_RULE not in opening_turn(goal)
    assert SOLUTION_RULE not in opening_turn(argument_packet())
