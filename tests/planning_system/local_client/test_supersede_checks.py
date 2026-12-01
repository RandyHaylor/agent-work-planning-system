"""Supersede model checks on review-mode clients (build log #100, inventory rows K and L):
- SupersedeReview: an item citing a reference that a newer one superseded. Documents: shown the old cited lines, the
  diff-matched lines AND the whole newer copy; a deprecation or warning counts as no longer supported. User quotes:
  the quote-shaped question "given the user's newer statement, does this claim still hold; if not, what's wrong?".
- QuoteCheck: ONE call listing every earlier cited user quote, batched when there are many, each batch in a fresh
  conversation; only contradictions or replacements are flagged (not added detail); a label the reviewer made up is
  ignored, never a stuck review."""
from __future__ import annotations

import json

import pytest

from planning_system.local_client.review_mode import ReviewPacket, UnparseableVerdict, Verdict
from planning_system.local_client.review_mode.gsn_type_questions import TypeQuestionChain
from planning_system.local_client.review_mode.kind_dispatch import ReviewByKind
from planning_system.local_client.review_mode.quote_check import QuoteCheck
from planning_system.local_client.review_mode.review_conversation import ReviewConversation
from planning_system.local_client.review_mode.supersede_review import SupersedeReview
from planning_system.local_client.harness_adapters.fakes import FakeAiCliAdapter
from planning_system.local_client.review_mode.reviewer_backends.conversations import ReviewWorkerConversation
from planning_system.local_client.review_worker import ReviewWorker
from planning_system.local_client.review_worker.fakes import FakeReviewWorker


class Scripted(ReviewConversation):
    def __init__(self, *answers, shared=None):
        self.answers, self.turns, self.max_tokens = list(answers), [], []
        self.opened = shared if shared is not None else [self]

    def say(self, text, max_tokens=None):
        self.turns.append(text)
        self.max_tokens.append(max_tokens)
        return self.answers.pop(0)

    def fresh(self):
        """A new conversation that shares the remaining scripted answers (and the record of max_tokens)."""
        child = Scripted(shared=self.opened)
        child.answers, child.max_tokens = self.answers, self.max_tokens
        self.opened.append(child)
        return child

    @property
    def all_turns(self):
        return [turn for conversation in self.opened for turn in conversation.turns]


DOCUMENT = ReviewPacket.from_json({
    "review_id": "rev-t", "kind": "supersede", "node_title": "cache lifetime", "node_context_summary": "",
    "claim_tag": "documentation", "claim_text": "Entries expire after 72 hours [ref-old:2-2].",
    "citations": [{"citation": {"reference_id": "ref-old", "start_line": 2, "end_line": 2}, "origin": "document",
                   "quoted_text": "Entries expire after seventy two hours."}],
    "against_reference_id": "ref-new", "against_text": "Cache guide\nEntries expire after one day.\nDeprecated: TTL.",
    "comparisons": [{"citation": {"reference_id": "ref-old", "start_line": 2, "end_line": 2},
                     "old_text": "Entries expire after seventy two hours.",
                     "new_text": "Entries expire after one day."}]})

QUOTE = ReviewPacket.from_json({
    "review_id": "rev-s", "kind": "supersede", "node_title": "cache lifetime", "node_context_summary": "",
    "claim_tag": "requirement", "claim_text": "Entries live 72 hours [ref-old:2-2].",
    "citations": [{"citation": "[ref-old:2-2]", "origin": "user_exchange", "quoted_text": "Use 72 hours.",
                   "pre_text": "How long should entries live?"}],
    "against_reference_id": "ref-new",
    "subject": {"citation": "[ref-new:2-2]", "origin": "user_exchange", "quoted_text": "Make it 24 hours.",
                "pre_text": "Is 72 hours still right?"}})


def document_answer(still, broken=False, reason="r"):
    return json.dumps({"still_supported": still, "broken_page": broken, "reason": reason})


def test_document_supersede_shows_old_lines_matched_lines_and_the_whole_new_copy_in_one_turn():
    conversation = Scripted(document_answer(False, reason="now one day"))
    assert SupersedeReview().run(DOCUMENT, conversation) == Verdict(False, "no longer supported by ref-new: now one day")
    [turn] = conversation.turns
    for expected in ("NEW REVIEW rev-t", "CLAIM: Entries expire after 72 hours [ref-old:2-2].",
                     "CITED OLD LINES:\nEntries expire after seventy two hours.",
                     "THE SAME LINES IN THE NEW COPY (matched by diff):\nEntries expire after one day.",
                     "WHOLE NEW COPY:\nCache guide", "A deprecation or warning about the claimed thing",
                     '"still_supported"', '"broken_page"'):
        assert expected in turn


def test_document_supersede_pass_and_broken_page():
    assert SupersedeReview().run(DOCUMENT, Scripted(document_answer(True))) == \
        Verdict(True, "still supported by ref-new: r")
    assert SupersedeReview().run(DOCUMENT, Scripted(document_answer(True, broken=True, reason="login page"))) == \
        Verdict(False, "the new copy ref-new looks like an error or placeholder page: login page")


def test_quote_supersede_asks_the_quote_shaped_question():
    conversation = Scripted(json.dumps({"still_holds": False, "reason": "the user now wants 24 hours"}))
    assert SupersedeReview().run(QUOTE, conversation) == Verdict(
        False, "no longer holds given the user's newer statement ref-new: the user now wants 24 hours")
    [turn] = conversation.turns
    for expected in ("NEW REVIEW rev-s", "Given the user's newer statement, does this claim still hold? If not, "
                     "what's wrong?", "CLAIM: Entries live 72 hours [ref-old:2-2].",
                     'Agent asked: "How long should entries live?"\nUser answered: "Use 72 hours."',
                     'Agent asked: "Is 72 hours still right?"\nUser answered: "Make it 24 hours."', '"still_holds"'):
        assert expected in turn
    assert SupersedeReview().run(QUOTE, Scripted(json.dumps({"still_holds": True, "reason": "unrelated"}))) == \
        Verdict(True, "still holds given the user's newer statement ref-new: unrelated")


def test_supersede_unreadable_answer_raises():
    with pytest.raises(UnparseableVerdict):
        SupersedeReview().run(DOCUMENT, Scripted('{"supported": true}'))
    with pytest.raises(UnparseableVerdict):
        SupersedeReview().run(QUOTE, Scripted('{"holds": true}'))


def quote(i, text, pre="Q?"):
    return {"citation": {"reference_id": f"ref-q{i}", "start_line": 2, "end_line": 2}, "origin": "user_exchange",
            "quoted_text": text, "pre_text": pre, "said_at": f"2026-12-01T17:00:{i:02d}+00:00"}


def quote_packet(count):
    return ReviewPacket.from_json({
        "review_id": "rev-q", "kind": "quote_check", "node_title": "", "node_context_summary": "", "claim_tag": "",
        "claim_text": "", "against_reference_id": "ref-new",
        "subject": quote(0, "Make it 24 hours.", "Is 72 hours still right?") | {
            "citation": {"reference_id": "ref-new", "start_line": 2, "end_line": 2},
            "said_at": "2026-12-01T18:00:00+00:00"},
        "citations": [quote(i, f"answer {i}") for i in range(1, count + 1)]})


def changed(*items):
    return json.dumps({"changed": [{"quote": q, "reason": r} for q, r in items]})


def confirm(changes, reason="r"):
    return json.dumps({"changes": changes, "reason": reason})


def test_quote_check_lists_every_quote_in_one_call_and_returns_findings():
    conversation = Scripted(changed(("U2", "replaces 72 with 24")), confirm(True))
    verdict = QuoteCheck().run(quote_packet(3), conversation)
    assert verdict == Verdict(False, "contradicts or replaces U2 (ref-q2): replaces 72 with 24", None, ("ref-q2",))
    turn = conversation.all_turns[0]
    for expected in ('Agent asked: "Is 72 hours still right?"\nUser answered: "Make it 24 hours."',
                     '[U1] agent asked: "Q?" / user answered: "answer 1"', "[U3]", '"changed"'):
        assert expected in turn
    assert conversation.max_tokens[0] == 600


def test_quote_check_flags_only_contradictions_and_replacements():
    conversation = Scripted(changed())
    QuoteCheck().run(quote_packet(1), conversation)
    turn = conversation.all_turns[0]
    assert "contradicts or replaces" in turn and "Adding detail" in turn
    assert "narrows, widens" not in turn and "adds to" not in turn


def test_each_flag_is_confirmed_alone_in_a_fresh_conversation():
    """Live probe 2026-12-01: about 1 in 10 runs flagged the technology choice as replacing "no constraints". A flag
    counts only when a second, fresh call shown just the two answers says the newer answer changes the earlier one."""
    conversation = Scripted(changed(("U2", "replaces 72 with 24")), confirm(True, "24 is not 72"))
    verdict = QuoteCheck().run(quote_packet(3), conversation)
    assert verdict.findings == ("ref-q2",)
    confirmation = conversation.opened[-1]
    assert confirmation is not conversation.opened[1] and len(confirmation.turns) == 1
    [turn] = confirmation.turns
    assert '"answer 2"' in turn and '"Make it 24 hours."' in turn and "[U1]" not in turn and '"changes"' in turn


def test_the_confirmation_shows_the_two_answers_in_the_order_the_user_said_them():
    """Build log #167: the newly cited quote may have been said before the quote it is checked against."""
    packet = quote_packet(1)
    subject = packet.subject.__class__(**{**packet.subject.__dict__, "said_at": "2026-12-01T17:02:00+00:00"})
    later = packet.citations[0].__class__(**{**packet.citations[0].__dict__, "said_at": "2026-12-01T17:04:00+00:00"})
    packet = packet.__class__(**{**packet.__dict__, "subject": subject, "citations": (later,)})
    conversation = Scripted(changed(("U1", "x")), confirm(True))
    assert QuoteCheck().run(packet, conversation).findings == ("ref-q1",)
    turn = conversation.opened[-1].turns[0]
    assert turn.index('"Make it 24 hours."') < turn.index("NEWER ANSWER") < turn.index('"answer 1"')


def test_a_flag_the_confirmation_does_not_uphold_is_dropped():
    verdict = QuoteCheck().run(quote_packet(2), Scripted(changed(("U1", "x")), confirm(False, "different questions")))
    assert verdict == Verdict(True, "contradicts or replaces none of 2 earlier quotes")


def test_an_unreadable_confirmation_raises():
    with pytest.raises(UnparseableVerdict):
        QuoteCheck().run(quote_packet(1), Scripted(changed(("U1", "x")), "no idea"))


def test_quote_check_no_change_passes():
    assert QuoteCheck().run(quote_packet(2), Scripted(changed())) == \
        Verdict(True, "contradicts or replaces none of 2 earlier quotes")


def test_quote_check_batches_in_fresh_conversations_and_keeps_numbering():
    """Roadmap step 6 (build log #144): "A fresh Claude conversation for each quote-check batch", the first included."""
    first = Scripted(changed(), changed(("U45", "contradicts")), confirm(True))
    verdict = QuoteCheck(batch_size=40).run(quote_packet(45), first)
    assert first.opened[1] is not first.opened[2]                                 # one fresh conversation per batch
    assert [len(c.turns) for c in first.opened] == [0, 1, 1, 1]           # nothing on the review's own; 1 confirm
    assert "[U41]" in first.opened[2].turns[0] and "[U40]" not in first.opened[2].turns[0]
    assert verdict.findings == ("ref-q45",)


@pytest.mark.parametrize("worker_class", [FakeReviewWorker, ReviewWorker])
def test_each_quote_check_batch_on_claude_gets_a_new_claude_session(worker_class):
    """Roadmap step 6 (build log #144): "A fresh Claude conversation for each quote-check batch." """
    answers = iter([changed(), changed(("U45", "contradicts")), confirm(True)])
    adapter = FakeAiCliAdapter(lambda handle, prompt: next(answers))
    conversation = ReviewWorkerConversation(worker_class(adapter))
    verdict = QuoteCheck(batch_size=40).run(quote_packet(45), conversation)
    assert verdict.findings == ("ref-q45",)
    assert len(adapter.sessions) == 3 and not adapter.sessions[0].alive    # one session per batch, one per confirm
    assert ["[U41]" in s.prompts[-1] for s in adapter.sessions] == [False, True, False]


def test_quote_check_without_earlier_quotes_asks_nothing():
    conversation = Scripted()
    assert QuoteCheck().run(quote_packet(0), conversation).passed and conversation.turns == []


def test_quote_check_ignores_a_label_it_did_not_list():
    """A label the reviewer names that was not in its batch is ignored; the rest of the answer still counts."""
    verdict = QuoteCheck().run(quote_packet(2), Scripted(changed(("U9", "x"), ("U2", "replaces")), confirm(True)))
    assert verdict.findings == ("ref-q2",)
    assert QuoteCheck().run(quote_packet(2), Scripted(changed(("U9", "x")))).passed


def test_review_by_kind_routes_supersede_and_quote_check():
    seen = []

    class Named:
        def __init__(self, name):
            self.name = name

        def run(self, packet, conversation):
            seen.append(self.name)
            return Verdict(True, self.name)

    method = ReviewByKind(Named("content"), Named("supersede"), Named("quote_check"),
                          type_question=TypeQuestionChain())
    method.run(DOCUMENT, Scripted())
    method.run(quote_packet(1), Scripted())
    assert seen == ["supersede", "quote_check"]
