"""ElementTypeCheck: reviews one GSN element of the argument (build log #106, #124). First the statement, by the
configured method (the per-sentence question); then, in the same conversation, when the writer chose the type (a
content element; not a node's Goal), the GSN type question, asked the way the granularity asks it (one multi-part
turn in bulk, a yes/no chain in per_sentence: build log #137; `gsn_type_questions`). The writer proposes the type; the
reviewer judges it. Either failing fails the review.
User 2026-11-29: "Agents self classifying defeats the purpose." """
from __future__ import annotations

from .gsn_type_questions import TypeQuestion
from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .types import ReviewPacket, Verdict


class ElementTypeCheck(ReviewMethod):

    def __init__(self, statement_method: ReviewMethod, type_question: TypeQuestion):
        self._statement_method = statement_method
        self._type_question = type_question

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        statement = self._statement_method.run(packet, conversation)
        if not packet.judge_type:            # a node's Goal: every node is a Goal by design, nobody chose it
            return statement
        typed = self._type_question.ask(packet, conversation)
        if typed.right_type:
            return Verdict(statement.passed, statement.reason, statement.suggested_title)
        wrong = (f"wrong GSN type: {packet.element_type}"
                 + (f" should be {typed.suggested_type}" if typed.suggested_type else "")
                 + (f" ({typed.reason})" if typed.reason else ""))
        reason = wrong if statement.passed else f"{statement.reason}; {wrong}"
        return Verdict(False, reason, statement.suggested_title)
