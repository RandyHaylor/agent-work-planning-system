"""ElementTypeCheck (build log #106, #124): a GSN element is reviewed sentence by sentence, then, when its writer
chose the type (a content element), the reviewer judges its GSN type in the same conversation. A node's Goal is a Goal
by design, so its type is not put to the reviewer."""
import dataclasses

import pytest

from planning_system.local_client.review_mode.element_type_check import ElementTypeCheck
from planning_system.local_client.review_mode.gsn_type_questions import SingleTypeQuestion, TypeQuestionChain, type_turn
from planning_system.local_client.review_mode.kind_dispatch import ReviewByKind
from planning_system.local_client.review_mode.review_turns import opening_turn
from planning_system.local_client.review_mode.sentence_review import SentenceBySentenceReview
from planning_system.local_client.review_mode.types import ReviewPacket, UnparseableVerdict

PACKET = ReviewPacket.from_json({
    "review_id": "rev-e", "node_title": "cache lifetime", "node_context_summary": "", "kind": "element",
    "claim_text": "Entries live 72 hours.", "element_id": "G1", "element_type": "Context", "judge_type": True,
    "structure": "supported by: Sn1 (Solution) the user's answer",
    "citations": [{"citation": "[ref-1:2-2]", "origin": "user_exchange", "quoted_text": "Use 72 hours."}]})
STATEMENT_PASSES = ('{"ready": true}', '{"answer": "no", "reason": ""}', '{"suggested_title": null}')


class Scripted:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def say(self, text, max_tokens=None):
        self.sent.append(text)
        return self.answers.pop(0)

    def fresh(self):
        return self


def run(*answers, packet=PACKET, type_question=SingleTypeQuestion()):
    conversation = Scripted(*answers)
    verdict = ReviewByKind(SentenceBySentenceReview(), type_question=type_question).run(packet, conversation)
    return verdict, conversation.sent


def test_the_packet_reads_the_element_fields():
    assert (PACKET.kind, PACKET.element_id, PACKET.element_type, PACKET.judge_type) == ("element", "G1", "Context",
                                                                                        True)


def test_the_opening_turn_shows_the_element_and_its_place_in_the_argument():
    text = opening_turn(PACKET)
    assert "GSN ELEMENT: G1 (Context)" in text and "supported by: Sn1 (Solution)" in text


def test_supported_and_right_type_passes():
    verdict, sent = run(*STATEMENT_PASSES, '{"right_type": true, "suggested_type": null, "reason": ""}')
    assert verdict.passed and sent[-1] == type_turn(PACKET)
    assert "Is Context the right GSN type" in sent[-1] and "SCSC Assurance Case Working Group" in sent[-1]


def test_wrong_type_fails_even_when_every_sentence_is_supported():
    verdict, _ = run(*STATEMENT_PASSES,
                     '{"right_type": false, "suggested_type": "Goal", "reason": "a claim, not a setting"}')
    assert not verdict.passed
    assert verdict.reason == "wrong GSN type: Context should be Goal (a claim, not a setting)"


def test_unsupported_and_wrong_type_name_both():
    verdict, _ = run('{"ready": true}', '{"answer": "yes", "reason": "no 72"}', '{"suggested_title": null}',
                     '{"right_type": false, "suggested_type": "Goal", "reason": ""}')
    assert verdict.reason == "sentence 1 unsupported: no 72; wrong GSN type: Context should be Goal"


def test_the_yes_no_chain_fails_a_wrong_type_naming_the_suggestion():
    verdict, sent = run(*STATEMENT_PASSES, '{"answer": "no", "reason": "a claim, not a setting"}',
                        '{"answer": "yes", "reason": ""}', type_question=TypeQuestionChain())
    assert verdict.reason == "wrong GSN type: Context should be Goal (a claim, not a setting)" and len(sent) == 5


def test_an_unreadable_type_answer_is_unparseable():
    with pytest.raises(UnparseableVerdict):
        run(*STATEMENT_PASSES, "maybe")


def test_a_node_goal_gets_no_type_question():
    goal = dataclasses.replace(PACKET, element_id="N7", element_type="Goal", judge_type=False)
    verdict, sent = run(*STATEMENT_PASSES, packet=goal)
    assert verdict.passed and len(sent) == 3 and "GSN TYPE CHECK" not in sent[-1]


def test_every_element_goes_through_the_type_check():
    type_question = TypeQuestionChain()
    assert isinstance(ReviewByKind(SentenceBySentenceReview(), type_question=type_question)._by_kind["element"], ElementTypeCheck)
