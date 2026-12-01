"""The gap check before a task starts (roadmap step 12): the reviewer judges the worker brief. per_sentence asks
fixed yes/no questions one per turn (each "no" is a gap); bulk asks once for the list of gaps."""
import json

import pytest

from planning_system.local_client.review_mode.gap_check import GAP_QUESTIONS, BulkGapCheck, GapQuestionChain
from planning_system.local_client.review_mode.reviewer_backends.backend_factory import review_method_for
from planning_system.local_client.review_mode.types import KIND_GAP_CHECK, ReviewPacket, UnparseableVerdict

BRIEF = "Write the maze generator. YOU ONLY DO THIS ONE JOB (maze generator, task 7), PER THESE RULES: ..."
PACKET = ReviewPacket("rev-g", "maze generator", "Generates mazes.", BRIEF, (), KIND_GAP_CHECK)


class Scripted:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def say(self, text, max_tokens=None):
        self.sent.append(text)
        return self.answers.pop(0)

    def fresh(self):
        return self


def yes(reason=""):
    return json.dumps({"answer": "yes", "reason": reason})


def no(reason=""):
    return json.dumps({"answer": "no", "reason": reason})


def test_the_chain_asks_every_question_once_and_passes_when_all_are_yes():
    talk = Scripted(*[yes()] * len(GAP_QUESTIONS))
    verdict = GapQuestionChain().run(PACKET, talk)
    assert verdict.passed and verdict.findings == ()
    assert len(talk.sent) == len(GAP_QUESTIONS) and BRIEF in talk.sent[0]
    assert all(q.endswith("?") and q.count("?") == 1 for _, q in GAP_QUESTIONS)


def test_each_no_in_the_chain_is_one_gap_named_by_its_topic():
    answers = [yes()] * len(GAP_QUESTIONS)
    answers[1] = no("no file or folder named")
    answers[3] = no("no test command")
    verdict = GapQuestionChain().run(PACKET, Scripted(*answers))
    topics = [topic for topic, _ in GAP_QUESTIONS]
    assert not verdict.passed
    assert verdict.findings == (f"{topics[1]}: no file or folder named", f"{topics[3]}: no test command")
    assert "2 gaps" in verdict.reason


def test_bulk_asks_once_and_returns_the_gaps():
    talk = Scripted(json.dumps({"complete": False, "gaps": ["where: no file path", "done: no test command"]}))
    verdict = BulkGapCheck().run(PACKET, talk)
    assert len(talk.sent) == 1 and BRIEF in talk.sent[0]
    assert (verdict.passed, verdict.findings) == (False, ("where: no file path", "done: no test command"))
    assert BulkGapCheck().run(PACKET, Scripted(json.dumps({"complete": True, "gaps": []}))).passed


def test_an_unreadable_bulk_answer_is_unparseable():
    with pytest.raises(UnparseableVerdict):
        BulkGapCheck().run(PACKET, Scripted("I think it is fine"))


def test_the_granularity_picks_the_gap_check_method():
    bulk = review_method_for("bulk").run(PACKET, Scripted(json.dumps({"complete": True, "gaps": []})))
    chain = review_method_for("per_sentence").run(PACKET, Scripted(*[yes()] * len(GAP_QUESTIONS)))
    assert bulk.passed and chain.passed
