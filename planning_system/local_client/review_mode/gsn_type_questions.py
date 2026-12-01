"""TypeQuestion: how the reviewer is asked whether a GSN element has the right type (strategy).
SingleTypeQuestion (bulk): one turn with the six glosses, answered right_type / suggested_type (build log #113).
TypeQuestionChain (per_sentence): single yes/no questions, one per turn, mapped to the answer by code (build log #137;
user 2026-11-30: "both as yes/no chains IF the serial/local mode is set in profile"; "local gemma works better with
yes/no questions in a chain"). Mapping (agent interpretation): the presented type's question first; "yes" = right
type, stop. "no" = wrong type; then the other types in SUGGESTION_ORDER until the first "yes", which is the suggested
type; no "yes" = no suggestion.

The type definitions and questions below are our plain-English glosses of the GSN element types (GSN Community
Standard v3, SCSC Assurance Case Working Group, CC BY 4.0, https://scsc.uk/gsn), not the standard's wording. Assumption, Strategy and Justification were reworded by benchmark (build log #149)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from .review_conversation import ReviewConversation
from .review_turns import read_yes_no
from .types import ReviewPacket, UnparseableVerdict
from .verdict_parser import find_json_object

GSN_TYPES = (
    ("Goal", "a claim: something stated as true about the system, the requirement or the plan"),
    ("Strategy", "only names how a goal is argued by splitting it into sub-goals (e.g. \"Argue over each module\"); "
                 "not a reason, not a claim"),
    ("Solution", "a reference to an evidence item (a user quote, a document, test output), described briefly"),
    ("Context", "the setting a goal or strategy is stated in (scope, definitions, the environment); never a "
                "decision or requirement"),
    ("Assumption", "something taken as true with no evidence or argument behind it; never something the user "
                   "asked for or decided, or something a reference states"),
    ("Justification", "a reason why something in the argument is acceptable: a goal, a strategy, or a change to "
                      "the argument such as closing an element"),
)

TYPE_QUESTIONS = {
    "Goal": "Is this statement a claim: something stated as true about the system, the requirement or the plan?",
    "Strategy": "Does this statement only name how a goal is argued by splitting it into sub-goals (for example "
                "\"Argue over each module\"), rather than give a reason or make a claim?",
    "Solution": "Is this statement a brief description of a reference to an evidence item (a user quote, a "
                "document, test output)?",
    "Context": "Does this statement only give the setting a goal or strategy is stated in (scope, definitions, the "
               "environment), and state no decision or requirement?",
    "Assumption": "Is this statement taken as true with no evidence or argument behind it at all, rather than "
                  "something the user asked for or decided, or something a reference states?",
    "Justification": "Does this statement give a reason why something in the argument is acceptable: a goal, a "
                     "strategy, or a change to the argument such as closing an element?",
}
SUGGESTION_ORDER = ("Goal", "Solution", "Context", "Assumption", "Justification", "Strategy")

_STANDARD = ("We model planning arguments on GSN (Goal Structuring Notation, GSN Community Standard v3, SCSC "
             "Assurance Case Working Group).")


@dataclass(frozen=True)
class TypeAnswer:
    right_type: bool
    suggested_type: Optional[str]
    reason: str


class TypeQuestion(ABC):

    @abstractmethod
    def ask(self, packet: ReviewPacket, conversation: ReviewConversation) -> TypeAnswer:
        """Raises UnparseableVerdict when an answer is unreadable."""


class SingleTypeQuestion(TypeQuestion):

    def ask(self, packet: ReviewPacket, conversation: ReviewConversation) -> TypeAnswer:
        return read_type_answer(conversation.say(type_turn(packet)))


class TypeQuestionChain(TypeQuestion):

    def ask(self, packet: ReviewPacket, conversation: ReviewConversation) -> TypeAnswer:
        presented = read_yes_no(conversation.say(chain_turn(packet, packet.element_type, first=True)))
        if presented.yes:
            return TypeAnswer(True, None, presented.reason)
        return TypeAnswer(False, self._first_fitting_type(packet, conversation), presented.reason)

    @staticmethod
    def _first_fitting_type(packet: ReviewPacket, conversation: ReviewConversation) -> Optional[str]:
        for gsn_type in SUGGESTION_ORDER:
            if gsn_type != packet.element_type and read_yes_no(
                    conversation.say(chain_turn(packet, gsn_type))).yes:
                return gsn_type
        return None


def chain_turn(packet: ReviewPacket, gsn_type: str, first: bool = False) -> str:
    lead = (f"GSN TYPE CHECK. {_STANDARD} Element {packet.element_id} is presented as a {packet.element_type}. "
            "I will ask yes/no questions about its statement, one at a time.\n" if first else "")
    return (lead + f'Statement: "{packet.claim_text}"\n{TYPE_QUESTIONS[gsn_type]}\n'
            'Reply with exactly {"answer": "yes"|"no", "reason": "<=15 words"}.')


def type_turn(packet: ReviewPacket) -> str:
    definitions = "\n".join(f" - {name}: {meaning}" for name, meaning in GSN_TYPES)
    return (
        f"GSN TYPE CHECK. {_STANDARD} Element {packet.element_id} is presented as a {packet.element_type}. "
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
