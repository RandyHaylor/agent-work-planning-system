"""ElementTypeCheck (build log #106): a GSN case element is reviewed sentence by sentence like any item, then the
reviewer judges its GSN type in the same conversation. The writer proposes the type; the reviewer decides."""
import pytest

from planning_system.local_client.review_mode.element_type_check import ElementTypeCheck, type_turn
from planning_system.local_client.review_mode.kind_dispatch import ReviewByKind
from planning_system.local_client.review_mode.review_turns import opening_turn
from planning_system.local_client.review_mode.sentence_review import SentenceBySentenceReview
from planning_system.local_client.review_mode.types import ReviewPacket, UnparseableVerdict

PACKET = ReviewPacket.from_json({
    "review_id": "rev-e", "node_title": "cache lifetime", "node_context_summary": "", "kind": "case_element",
    "claim_text": "Entries live 72 hours.", "element_id": "G1", "element_type": "Context",
    "structure": "supported by: Sn1 (Solution) the user's answer",
    "citations": [{"citation": "[ref-1:2-2]", "origin": "user_exchange", "quoted_text": "Use 72 hours."}]})


class Scripted:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def say(self, text, max_tokens=None):
        self.sent.append(text)
        return self.answers.pop(0)

    def fresh(self):
        return self


def run(*answers):
    conversation = Scripted(*answers)
    verdict = ReviewByKind(SentenceBySentenceReview()).run(PACKET, conversation)
    return verdict, conversation.sent


def test_the_packet_reads_the_element_fields():
    assert (PACKET.kind, PACKET.element_id, PACKET.element_type) == ("case_element", "G1", "Context")


def test_the_opening_turn_shows_the_element_and_its_place_in_the_case():
    text = opening_turn(PACKET)
    assert "GSN ELEMENT: G1 (Context)" in text and "supported by: Sn1 (Solution)" in text


def test_supported_and_right_type_passes():
    verdict, sent = run('{"ready": true}', '{"answer": "no", "reason": ""}', '{"suggested_title": null}',
                        '{"right_type": true, "suggested_type": null, "reason": ""}')
    assert verdict.passed and sent[-1] == type_turn(PACKET)
    assert "Is Context the right GSN type" in sent[-1] and "SCSC Assurance Case Working Group" in sent[-1]


def test_wrong_type_fails_even_when_every_sentence_is_supported():
    verdict, _ = run('{"ready": true}', '{"answer": "no", "reason": ""}', '{"suggested_title": null}',
                     '{"right_type": false, "suggested_type": "Goal", "reason": "a claim, not a setting"}')
    assert not verdict.passed
    assert verdict.reason == "wrong GSN type: Context should be Goal (a claim, not a setting)"


def test_unsupported_and_wrong_type_name_both():
    verdict, _ = run('{"ready": true}', '{"answer": "yes", "reason": "no 72"}', '{"suggested_title": null}',
                     '{"right_type": false, "suggested_type": "Goal", "reason": ""}')
    assert verdict.reason == "sentence 1 unsupported: no 72; wrong GSN type: Context should be Goal"


def test_an_unreadable_type_answer_is_unparseable():
    with pytest.raises(UnparseableVerdict):
        run('{"ready": true}', '{"answer": "no", "reason": ""}', '{"suggested_title": null}', "maybe")


def test_the_check_is_the_same_for_every_element_type():
    assert isinstance(ReviewByKind(SentenceBySentenceReview())._by_kind["case_element"], ElementTypeCheck)
