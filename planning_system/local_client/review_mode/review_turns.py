"""Private: the review turn protocol: what each turn says and how its answer is read.
Opening turn (rules + claim + references) -> one turn per sentence (user 2026-11-27: "does this sentence make a
claim not fully supported by an included user or document reference") -> title turn. Replaces the one-shot
review_prompt (build log #55)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .types import ResolvedCitation, ReviewPacket, UnparseableVerdict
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


def opening_turn(packet: ReviewPacket) -> str:
    return (
        f"NEW REVIEW {packet.review_id}. Ignore every earlier review in this session.\n"
        "You check a planning item's claim against its included references. I will send the claim's sentences "
        f"one at a time. For each I ask: {SENTENCE_QUESTION}\n"
        + _RULES
        + 'Answer every sentence with exactly one JSON object, nothing else: '
        '{"answer": "yes"|"no", "reason": "<=15 words: what is unsupported; empty when no"}\n\n'
        + _claim_and_references(packet, _CONTRADICTION_QUESTIONS_NOTE)
        + '\nReply now with exactly {"ready": true}.'
    )


def sentence_turn(number: int, total: int, sentence: str) -> str:
    return (f'Sentence {number} of {total}: "{sentence}"\n{SENTENCE_QUESTION}\n'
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
    numbered = "\n".join(f"{number}. {sentence}" for number, sentence in enumerate(sentences, start=1))
    return (
        f"NEW REVIEW {packet.review_id}. Ignore every earlier review in this session.\n"
        "You check a planning item's claim against its included references. Ask of EVERY numbered sentence "
        f"below: {SENTENCE_QUESTION}\n"
        + _RULES + "\n"
        + _claim_and_references(packet, RELIED_ON_CONTRADICTION_RULE)
        + f"\nNUMBERED SENTENCES OF THE CLAIM:\n{numbered}\n\n"
        + _title_rules(packet.node_title, "Also: ")
        + 'Reply with exactly one JSON object, nothing else: {"unsupported": [{"sentence": <number>, '
        '"reason": "<=15 words: what is unsupported"}], "suggested_title": null|"<noun phrase>"} '
        '(an empty "unsupported" list when every sentence is supported).'
    )


def _claim_and_references(packet: ReviewPacket, contradiction_line: str) -> str:
    return (_element_lines(packet)
            + f"NODE TITLE: {packet.node_title}\n"
            f"NODE CONTEXT SUMMARY: {packet.node_context_summary}\n"
            f"FULL CLAIM:\n{packet.claim_text}\n\n"
            "INCLUDED REFERENCES:\n"
            + ("\n".join(reference_block(i, c) for i, c in enumerate(packet.citations)) or "(none)\n")
            + _relied_on_lines(packet, contradiction_line))


def _relied_on_lines(packet: ReviewPacket, contradiction_line: str) -> str:
    """The Goals and Strategies directly under the element (build log #134): claims it relies on, each reviewed on its
    own, so a sentence one of them states counts as supported. They are not references. A sentence that contradicts
    one is not supported (build log #135; user 2026-11-30: "Yes, contradiction fails"): bulk states the rule here,
    beside the claims, so the shared rules (and every element without relied-on claims) read as before; per_sentence
    instead asks a yes/no question per claim (build log #137) and says so here."""
    if not packet.relies_on:
        return ""
    return ("\nCLAIMS THIS RELIES ON (reviewed separately; not references: a sentence that one of these claims "
            "states counts as supported):\n" + "\n".join(f"- {claim}" for claim in packet.relies_on) + "\n"
            + contradiction_line + "\n")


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
    if citation.pre_text:
        lines.append(f"PRE-INPUT CONTEXT (what the agent had said before this user input):\n{citation.pre_text}")
    if citation.full_text:
        lines.append(f"FULL ENTRY:\n{citation.full_text}")
    lines.append(f"CITED TEXT:\n{citation.quoted_text}\n")
    return "\n".join(lines)
