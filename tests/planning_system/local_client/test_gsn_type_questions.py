"""GSN type check as a yes/no chain in per_sentence granularity (build log #137). User 2026-11-30: "both as yes/no
chains IF the serial/local mode is set in profile". Bulk keeps the one multi-part question."""
import json

import pytest

from planning_system.local_client.review_mode.gsn_type_questions import (
    SUGGESTION_ORDER, TYPE_QUESTIONS, SingleTypeQuestion, TypeAnswer, TypeQuestionChain, chain_turn, type_turn)
from planning_system.local_client.review_mode.reviewer_backends.backend_factory import review_method_for
from planning_system.local_client.review_mode.types import ReviewPacket, UnparseableVerdict

PACKET = ReviewPacket.from_json({
    "review_id": "rev-t", "node_title": "cache", "node_context_summary": "", "kind": "element",
    "claim_text": "We decided to store cache entries in Redis.", "element_id": "C1", "element_type": "Context",
    "judge_type": True, "citations": []})


def test_targeted_questions_for_the_type_gaps_and_closing_notes():
    """Roadmap step 9 (build log #149, benched): a requirement passed as an Assumption, a Justification as a Strategy,
    and closing notes failed as "Justification should be Goal". The questions and bulk glosses now say what each
    type is NOT and that a Justification may give the reason for a change such as closing an element."""
    from planning_system.local_client.review_mode.gsn_type_questions import GSN_TYPES
    assert "rather than something the user asked for or decided" in TYPE_QUESTIONS["Assumption"]
    assert "rather than give a reason or make a claim" in TYPE_QUESTIONS["Strategy"]
    assert "closing an element" in TYPE_QUESTIONS["Justification"]
    glosses = dict(GSN_TYPES)
    assert "never something the user asked for" in glosses["Assumption"]
    assert "not a reason" in glosses["Strategy"] and "closing an element" in glosses["Justification"]


class Scripted:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def say(self, text, max_tokens=None):
        self.sent.append(text)
        return self.answers.pop(0)


def yes(reason=""):
    return json.dumps({"answer": "yes", "reason": reason})


def no(reason=""):
    return json.dumps({"answer": "no", "reason": reason})


def test_one_question_per_gsn_type_each_a_single_yes_no_question():
    assert set(TYPE_QUESTIONS) == {"Goal", "Strategy", "Solution", "Context", "Assumption", "Justification"}
    assert all(q.endswith("?") and q.count("?") == 1 for q in TYPE_QUESTIONS.values())
    assert SUGGESTION_ORDER == ("Goal", "Solution", "Context", "Assumption", "Justification", "Strategy")


def test_yes_to_the_presented_type_is_the_right_type_and_stops():
    conversation = Scripted(yes("only the setting"))
    assert TypeQuestionChain().ask(PACKET, conversation) == TypeAnswer(True, None, "only the setting")
    assert len(conversation.sent) == 1
    first = conversation.sent[0]
    assert TYPE_QUESTIONS["Context"] in first and "SCSC Assurance Case Working Group" in first
    assert '"We decided to store cache entries in Redis."' in first and '"answer": "yes"|"no"' in first


def test_no_then_the_other_types_in_order_until_the_first_yes():
    conversation = Scripted(no("a design decision"), yes("a claim"))
    assert TypeQuestionChain().ask(PACKET, conversation) == TypeAnswer(False, "Goal", "a design decision")
    assert conversation.sent[1] == chain_turn(PACKET, "Goal")


def test_the_presented_type_is_skipped_in_the_suggestion_order():
    solution = ReviewPacket.from_json({**_json(PACKET), "element_type": "Goal"})
    conversation = Scripted(no("an evidence pointer"), yes())
    assert TypeQuestionChain().ask(solution, conversation) == TypeAnswer(False, "Solution", "an evidence pointer")
    assert TYPE_QUESTIONS["Solution"] in conversation.sent[1]


def test_no_to_every_type_is_wrong_type_without_a_suggestion():
    conversation = Scripted(*([no("x")] + [no()] * 5))
    assert TypeQuestionChain().ask(PACKET, conversation) == TypeAnswer(False, None, "x")
    assert len(conversation.sent) == 6


def test_an_unreadable_chain_answer_is_unparseable():
    with pytest.raises(UnparseableVerdict):
        TypeQuestionChain().ask(PACKET, Scripted("maybe"))


def test_the_single_question_reads_right_type_and_suggestion():
    conversation = Scripted('{"right_type": false, "suggested_type": "Goal", "reason": "a claim"}')
    assert SingleTypeQuestion().ask(PACKET, conversation) == TypeAnswer(False, "Goal", "a claim")
    assert conversation.sent == [type_turn(PACKET)]


@pytest.mark.parametrize("granularity, expected", [("per_sentence", TypeQuestionChain), ("bulk", SingleTypeQuestion)])
def test_the_granularity_picks_the_type_question(granularity, expected):
    assert isinstance(review_method_for(granularity)._by_kind["element"]._type_question, expected)


def _json(packet):
    return {"review_id": packet.review_id, "node_title": packet.node_title, "node_context_summary": "",
            "kind": packet.kind, "claim_text": packet.claim_text, "element_id": packet.element_id,
            "element_type": packet.element_type, "judge_type": packet.judge_type, "citations": []}
