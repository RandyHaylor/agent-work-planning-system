"""ElementTypeCheck: reviews one GSN element of the argument (build log #106, #124). First the statement, by the
configured method (the per-sentence question); then, in the same conversation, when the writer chose the type (a
content element; not a node's Goal), one turn asking whether it is the right GSN element type. The writer proposes the
type; the reviewer judges it. Either failing fails the review.
User 2026-11-29: "Agents self classifying defeats the purpose."

The type definitions below are our plain-English glosses of the GSN element types (GSN Community Standard v3, SCSC
Assurance Case Working Group, CC BY 4.0, https://scsc.uk/gsn), not the standard's wording."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .types import ReviewPacket, UnparseableVerdict, Verdict
from .verdict_parser import find_json_object

GSN_TYPES = (
    ("Goal", "a claim: something stated as true about the system, the requirement or the plan"),
    ("Strategy", "how a goal is broken down into sub-goals (the line of argument), not a claim itself"),
    ("Solution", "a reference to an evidence item (a user quote, a document, test output), described briefly"),
    ("Context", "the setting a goal or strategy is stated in (scope, definitions, the environment); never a "
                "decision or requirement"),
    ("Assumption", "something taken as true without argument for this case"),
    ("Justification", "why a goal or strategy is acceptable"),
)


@dataclass(frozen=True)
class TypeAnswer:
    right_type: bool
    suggested_type: Optional[str]
    reason: str


def type_turn(packet: ReviewPacket) -> str:
    definitions = "\n".join(f" - {name}: {meaning}" for name, meaning in GSN_TYPES)
    return (
        f"GSN TYPE CHECK. We model planning arguments on GSN (Goal Structuring Notation, GSN Community Standard v3, "
        f"SCSC Assurance Case Working Group). Element {packet.element_id} is presented as a {packet.element_type}. "
        f"GSN element types (plain-English glosses):\n{definitions}\n"
        "Wrong-type examples: a design decision or a requirement presented as Context; a claim presented as a "
        "Solution or Assumption; an assumption the user never stated presented as Context.\n"
        f'Statement: "{packet.claim_text}"\n'
        f"Is {packet.element_type} the right GSN type for it as written? Reply with exactly "
        '{"right_type": true|false, "suggested_type": null|"<GSN type>", "reason": "<=15 words"}.'
    )


def read_type_answer(answer: str) -> TypeAnswer:
    data = find_json_object(answer, lambda d: isinstance(d.get("right_type"), bool))
    if data is None:
        raise UnparseableVerdict(f"no GSN type answer from reviewer: {answer[:300]!r}")
    suggested, reason = data.get("suggested_type"), data.get("reason")
    return TypeAnswer(data["right_type"], suggested.strip() if isinstance(suggested, str) and suggested.strip()
                      else None, reason.strip() if isinstance(reason, str) else "")


class ElementTypeCheck(ReviewMethod):

    def __init__(self, statement_method: ReviewMethod):
        self._statement_method = statement_method

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        statement = self._statement_method.run(packet, conversation)
        if not packet.judge_type:            # a node's Goal: every node is a Goal by design, nobody chose it
            return statement
        typed = read_type_answer(conversation.say(type_turn(packet)))
        if typed.right_type:
            return Verdict(statement.passed, statement.reason, statement.suggested_title)
        wrong = (f"wrong GSN type: {packet.element_type}"
                 + (f" should be {typed.suggested_type}" if typed.suggested_type else "")
                 + (f" ({typed.reason})" if typed.reason else ""))
        reason = wrong if statement.passed else f"{statement.reason}; {wrong}"
        return Verdict(False, reason, statement.suggested_title)
