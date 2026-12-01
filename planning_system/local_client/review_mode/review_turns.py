"""Private: the review turn protocol: what each turn says and how its answer is read.
Opening turn (rules + claim + references) -> one turn per sentence (user 2026-11-27: "does this sentence make a
claim not fully supported by an included user or document reference") -> title turn. Replaces the one-shot
review_prompt (build log #55). Two checks share the protocol (build log #141; user 2026-12-01: "Yes, two checks"):
the evidence check asks that question; the argument check asks whether the elements under it, taken together,
support the sentence."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from .types import CHECK_ARGUMENT, ResolvedCitation, ReviewPacket, UnparseableVerdict
from .verdict_parser import find_json_object

SENTENCE_QUESTION = ("Does this sentence make a claim not fully supported by an included user or document "
                     "reference?")


@dataclass(frozen=True)
class SentenceAnswer:
    unsupported_claim: bool    # True = "yes": the sentence makes a claim the references don't fully support
    reason: str


_RULES = (
    "Rules:\n"
    " - A brief confirmation ('yes', 'A', 'ok', 'go') supports exactly what the PRE-INPUT CONTEXT "
    "question or proposal offered, nothing more.\n"
    " - Any detail (number, version, product, extra item, extra behaviour, stronger wording) not stated in "
    "an included reference is not supported.\n"
    " - A sentence that contradicts a reference makes an unsupported claim.\n"
    " - Leaving out something a reference says is not a failure: references often say more than a claim needs.\n"
    " - Citation markers such as [ref-1:2-3] are not claims themselves.\n"
)


ARGUMENT_QUESTION = ("Does this sentence make a claim that the elements under it, taken together, do not "
                     "support?")

_ARGUMENT_RULES = (
    "Rules:\n"
    " - The elements under it are reviewed separately: take each one's statement as true; do not re-check its "
    "evidence.\n"
    " - A sentence is supported when it follows from the elements under it, its context and its included "
    "references, taken together; it may combine or sum them up.\n"
    " - Any detail (number, version, product, extra item, extra behaviour, stronger wording) that none of them "
    "states is not supported.\n"
    " - A brief confirmation ('yes', 'A', 'ok', 'go') in a reference supports exactly what the PRE-INPUT CONTEXT "
    "question or proposal offered, nothing more.\n"
    " - Leaving out something they say is not a failure.\n"
    " - Citation markers such as [ref-1:2-3] are not claims themselves.\n"
)


@dataclass(frozen=True)
class _CheckWording:
    """What one check asks (build log #141): the evidence check (today's question) or the argument check."""
    task: str
    question: str
    rules: str
    material: Callable[[ReviewPacket, str], str]     # (packet, contradiction line) -> what it is checked against


def wording(packet: ReviewPacket) -> _CheckWording:
    """The check the server chose from the element's structure (element packets only)."""
    return _ARGUMENT if packet.check == CHECK_ARGUMENT else _EVIDENCE


def opening_turn(packet: ReviewPacket) -> str:
    check = wording(packet)
    return (
        f"NEW REVIEW {packet.review_id}. Ignore every earlier review in this session.\n"
        f"{check.task} I will send the claim's sentences one at a time. For each I ask: {check.question}\n"
        + check.rules
        + 'Answer every sentence with exactly one JSON object, nothing else: '
        '{"answer": "yes"|"no", "reason": "<=15 words: what is unsupported; empty when no"}\n\n'
        + check.material(packet, _CONTRADICTION_QUESTIONS_NOTE)
        + '\nReply now with exactly {"ready": true}.'
    )


def sentence_turn(number: int, total: int, sentence: str, question: str = SENTENCE_QUESTION) -> str:
    return (f'Sentence {number} of {total}: "{sentence}"\n{question}\n'
            'Reply with exactly {"answer": "yes"|"no", "reason": "..."}.')


def contradiction_turn(sentence: str, claim: str) -> str:
    """Per_sentence only (build log #137): one yes/no turn per relied-on claim, in place of the rule line."""
    return (f'Sentence: "{sentence}"\nDoes this sentence contradict this claim: "{claim}"?\n'
            'Reply with exactly {"answer": "yes"|"no", "reason": "<=15 words"}.')


def title_turn(node_title: str) -> str:
    return (_title_rules(node_title, "Last: ")
            + 'Reply with exactly {"suggested_title": null} if the title is fine, else '
            '{"suggested_title": "<noun phrase>"}.')


def bulk_turn(packet: ReviewPacket, sentences: list[str]) -> str:
    """One turn: the same rules and question as the per-sentence turns, asked of every numbered sentence at once,
    plus the title check."""
    check = wording(packet)
    numbered = "\n".join(f"{number}. {sentence}" for number, sentence in enumerate(sentences, start=1))
    return (
        f"NEW REVIEW {packet.review_id}. Ignore every earlier review in this session.\n"
        f"{check.task} Ask of EVERY numbered sentence below: {check.question}\n"
        + check.rules + "\n"
        + check.material(packet, RELIED_ON_CONTRADICTION_RULE)
        + f"\nNUMBERED SENTENCES OF THE CLAIM:\n{numbered}\n\n"
        + _title_rules(packet.node_title, "Also: ")
        + 'Reply with exactly one JSON object, nothing else: {"unsupported": [{"sentence": <number>, '
        '"reason": "<=15 words: what is unsupported"}], "suggested_title": null|"<noun phrase>"} '
        '(an empty "unsupported" list when every sentence is supported).'
    )


# Build log #145: local gemma failed Solutions worded "The user's answer on X." 0/5 ("Reference does not state this is
# the user's answer"); with this line 5/5. Sent on the evidence check of Solutions only.
SOLUTION_RULE = ("SOLUTION: this element is a GSN Solution: its statement only names its evidence item (for example "
                 "\"The user's answer on X\"). A sentence that describes an included reference as what it is (who gave "
                 "it, what it answers or approves) is supported by that reference.")


# Build log #153 (roadmap step 11; user: "Only 'agent said X'"): an agent's recorded words back only that it said them.
# Sent on both checks, only when the packet cites agent_text.
AGENT_TEXT_RULE = ("AGENT TEXT: a reference with origin=agent_text is an agent's own words. It supports only a sentence "
                   "saying that this agent said it (\"agent W said X\"), never X itself: X needs other evidence.")


def _agent_text_rule(packet: ReviewPacket) -> str:
    return AGENT_TEXT_RULE + "\n" if any(c.origin == "agent_text" for c in packet.citations) else ""


def _evidence_material(packet: ReviewPacket, _contradiction_line: str) -> str:
    """The evidence check: an element with nothing under it, so it relies on no claims (build log #141)."""
    return (_element_lines(packet)
            + (SOLUTION_RULE + "\n" if packet.element_type == "Solution" else "")
            + _agent_text_rule(packet)
            + f"NODE TITLE: {packet.node_title}\n"
            f"NODE CONTEXT SUMMARY: {packet.node_context_summary}\n"
            f"FULL CLAIM:\n{packet.claim_text}\n\n"
            "INCLUDED REFERENCES:\n"
            + ("\n".join(reference_block(i, c) for i, c in enumerate(packet.citations)) or "(none)\n"))


# A sentence that contradicts a relied-on claim is not supported (build log #135; user 2026-11-30: "Yes,
# contradiction fails"): bulk states the rule beside the elements under it; per_sentence instead asks a yes/no
# question per claim (build log #137) and says so there.
RELIED_ON_CONTRADICTION_RULE = ("Rule: a sentence that contradicts a relied-on claim or a cited reference is not "
                                "supported, even when a reference supports it.")
_CONTRADICTION_QUESTIONS_NOTE = "After a sentence I may also ask whether it contradicts one of these claims."


def _element_lines(packet: ReviewPacket) -> str:
    """A GSN case element (build log #106): its identifier, type and neighbours; the claim is its statement and the
    included references are its own references and those of the Solutions directly under it."""
    if not packet.element_type:
        return ""
    return (f"GSN ELEMENT: {packet.element_id} ({packet.element_type})\n"
            f"ITS PLACE IN THE CASE:\n{packet.structure or '(no links)'}\n")


def _argument_material(packet: ReviewPacket, contradiction_line: str) -> str:
    """The argument check (build log #141): the claim, the elements under it (reached through a Strategy, marked
    "under S1"), the Context/Assumption/Justification it is stated in, and the references of its own and of the
    Solutions under it."""
    under = "\n".join(f"- {claim}" for claim in packet.relies_on) or "(no Goals or Strategies; see references)"
    context = "\n".join(f"- {line}" for line in packet.context) or "(none)"
    return (_element_lines(packet)
            + _agent_text_rule(packet)
            + f"NODE TITLE: {packet.node_title}\n"
            f"NODE CONTEXT SUMMARY: {packet.node_context_summary}\n"
            f"FULL CLAIM:\n{packet.claim_text}\n\n"
            "ELEMENTS UNDER IT (relied-on claims, each reviewed separately: take each statement as given):\n"
            f"{under}\n"
            f"ITS CONTEXT:\n{context}\n"
            "INCLUDED REFERENCES (its own and those of the Solutions under it):\n"
            + ("\n".join(reference_block(i, c) for i, c in enumerate(packet.citations)) or "(none)\n")
            + "\n" + contradiction_line + "\n")


_EVIDENCE = _CheckWording("You check a planning item's claim against its included references.", SENTENCE_QUESTION,
                          _RULES, _evidence_material)
_ARGUMENT = _CheckWording("You check whether the elements directly under a GSN element, taken together, support its "
                          "claim.", ARGUMENT_QUESTION, _ARGUMENT_RULES, _argument_material)


def _title_rules(node_title: str, lead: str) -> str:
    return (
        f'{lead}the node title is "{node_title}". It must be a 1-5 word NOUN PHRASE naming the TOPIC (1-50 chars), '
        "staying within what the references say. Sentences and rules are the wrong shape.\n"
        '  Good: "vendor placement", "phrase character voice", "back end stack"\n'
        '  Bad shape: "Phrases must be in-character" -> "phrase character voice"\n'
        '  Bad scope: cited "yes [to vendor on even floors]", title "vendor every other floor with stair '
        'exclusion" -> "vendor placement"\n'
    )


@dataclass(frozen=True)
class BulkAnswer:
    unsupported: dict[int, str]          # sentence number -> reason
    suggested_title: Optional[str]


def read_bulk_answer(answer: str, sentence_count: int) -> BulkAnswer:
    data = find_json_object(answer, lambda d: isinstance(d.get("unsupported"), list))
    if data is None:
        raise UnparseableVerdict(f"no bulk answer from reviewer: {answer[:300]!r}")
    unsupported = {}
    for item in data["unsupported"]:
        number = item.get("sentence") if isinstance(item, dict) else None
        if not isinstance(number, int) or not 1 <= number <= sentence_count:
            raise UnparseableVerdict(f"bulk answer names no valid sentence: {item!r}")
        reason = item.get("reason")
        unsupported[number] = reason.strip() if isinstance(reason, str) else ""
    title = data.get("suggested_title")
    return BulkAnswer(unsupported, title.strip() if isinstance(title, str) and title.strip() else None)


@dataclass(frozen=True)
class YesNoAnswer:
    yes: bool
    reason: str


def read_yes_no(answer: str) -> YesNoAnswer:
    """Any {"answer": "yes"|"no", "reason": ...} turn."""
    data = find_json_object(answer, lambda d: str(d.get("answer", "")).strip().lower() in ("yes", "no"))
    if data is None:
        raise UnparseableVerdict(f"no yes/no answer from reviewer: {answer[:300]!r}")
    reason = data.get("reason")
    return YesNoAnswer(str(data["answer"]).strip().lower() == "yes", reason.strip() if isinstance(reason, str) else "")


def read_sentence_answer(answer: str) -> SentenceAnswer:
    read = read_yes_no(answer)
    return SentenceAnswer(read.yes, read.reason)


def read_title_answer(answer: str) -> Optional[str]:
    data = find_json_object(answer, lambda d: "suggested_title" in d)
    if data is None:
        raise UnparseableVerdict(f"no title answer from reviewer: {answer[:300]!r}")
    title = data["suggested_title"]
    return title.strip() if isinstance(title, str) and title.strip() else None


def reference_block(index: int, citation: ResolvedCitation) -> str:
    lines = [f"--- reference[{index}] {citation.citation} origin={citation.origin} ---"]
    if citation.provenance:
        lines.append(f"PROVENANCE: {citation.provenance}")
    if citation.origin == "user_exchange":
        return "\n".join(lines + _user_exchange_lines(citation))
    if citation.full_text:
        lines.append(f"FULL ENTRY:\n{citation.full_text}")
    lines.append(f"CITED TEXT:\n{citation.quoted_text}\n")
    return "\n".join(lines)


def _user_exchange_lines(citation: ResolvedCitation) -> list[str]:
    lines = []
    if citation.pre_text:
        lines.append("PRE-INPUT CONTEXT (what the agent had said before this user input; NOT the user's words):\n"
                     f"{citation.pre_text}\nEND OF PRE-INPUT CONTEXT")
    if citation.full_text and citation.full_text != citation.quoted_text:
        lines.append(f"USER INPUT (the user's own words, all of them):\n{citation.full_text}")
    lines.append(f"CITED TEXT (the user's own words):\n{citation.quoted_text}\n")
    return lines
