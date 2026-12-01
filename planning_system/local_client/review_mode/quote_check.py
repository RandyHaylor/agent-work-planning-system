"""QuoteCheck: the all-quotes check (build log #100, inventory row K). ONE call lists the new user statement and every
earlier user quote cited in the project and asks which ones it contradicts or replaces (not added detail); batched
when the quotes don't fit one prompt, each batch (the first too) in a FRESH conversation so one batch's labels can't
leak into the next and earlier reviews can't leak in (for claude_code a new `claude -p` session; build log #144). A label the reviewer names that was not in its batch is ignored. The flagged quotes are returned as findings (reference ids); the server
supersedes at once, the one said earlier by the one said later (build log #168: "new" here means newly cited, not
said later). Prompt: experiment Q2 in planning/experiments/supersede/run.py, narrowed to
contradictions."""
from __future__ import annotations

import logging

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .types import ResolvedCitation, ReviewPacket, UnparseableVerdict, Verdict
from .verdict_parser import find_json_object

DEFAULT_BATCH_SIZE = 40          # quotes per call
CHECK_MAX_TOKENS = 600           # the experiment's budget for the list

CHANGE_RULE = ("Flag an earlier quote only if the new statement contradicts or replaces it: the user now wants "
               "something different from what that quote said (another value, the opposite, or no longer wanting "
               "it). Adding detail, saying more about the same thing, repeating or agreeing with it, or talking "
               "about something else is not a contradiction.")
ALL_QUOTES = ("NEW REVIEW {review_id}. Ignore every earlier review in this session.\n"
              "You check whether a user's NEW STATEMENT contradicts or replaces anything they said earlier. "
              + CHANGE_RULE +
              '\n\nNEW STATEMENT:\n{new}\n\nEARLIER QUOTES:\n{quotes}\n\nList every earlier quote the new statement '
              'contradicts or replaces. Reply with exactly one JSON object: '
              '{{"changed": [{{"quote": "U1", "reason": "<=15 words"}}]}} (empty list if none).')
CONFIRM = ("NEW REVIEW {review_id}. Ignore every earlier review in this session.\n"
           "Two answers from the same user. Does the newer answer change something the earlier answer settled "
           "(another value, the opposite, or no longer wanting it)? An answer settles only what its question asked "
           "about: a choice about something the earlier question did not ask about changes nothing.\n\n"
           "EARLIER ANSWER:\n{earlier}\n\nNEWER ANSWER:\n{new}\n\n"
           'Reply with exactly one JSON object: {{"changes": true|false, "reason": "<=15 words"}}')

log = logging.getLogger(__name__)


def _statement(quote: ResolvedCitation) -> str:
    return f'Agent asked: "{quote.pre_text}"\nUser answered: "{quote.quoted_text}"'


def _quote_line(label: str, quote: ResolvedCitation) -> str:
    return f'[{label}] agent asked: "{quote.pre_text}" / user answered: "{quote.quoted_text}"'


class QuoteCheck(ReviewMethod):

    def __init__(self, batch_size: int = DEFAULT_BATCH_SIZE):
        self._batch_size = batch_size

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        quotes = {f"U{n}": quote for n, quote in enumerate(packet.citations, start=1)}
        if packet.subject is None or not quotes:
            return Verdict(True, "no earlier user quotes to compare")
        labels = list(quotes)
        changed: dict[str, str] = {}
        for start in range(0, len(labels), self._batch_size):
            batch = labels[start:start + self._batch_size]
            prompt = ALL_QUOTES.format(review_id=packet.review_id, new=_statement(packet.subject),
                                       quotes="\n".join(_quote_line(label, quotes[label]) for label in batch))
            talk = conversation.fresh()          # every batch, the first included (build log #144)
            changed.update(self._read(talk.say(prompt, max_tokens=CHECK_MAX_TOKENS), batch))
        changed = {label: reason for label, reason in changed.items()
                   if self._confirmed(packet, quotes[label], conversation)}
        if not changed:
            return Verdict(True, f"contradicts or replaces none of {len(labels)} earlier quotes")
        ordered = sorted(changed, key=labels.index)
        reason = "; ".join(f"contradicts or replaces {label} ({quotes[label].reference_id}): {changed[label]}"
                           for label in ordered)
        findings = tuple(dict.fromkeys(quotes[label].reference_id for label in ordered))
        return Verdict(False, reason, None, findings)

    @staticmethod
    def _confirmed(packet: ReviewPacket, other: ResolvedCitation, conversation: ReviewConversation) -> bool:
        """A flag counts only if a fresh call shown just the two answers says the newer one changes the earlier one
        (build log #164: the list call alone flagged a non-contradiction in about 1 of 10 runs). The two are shown
        in the order the user said them, not the order they were cited (build log #168)."""
        first, then = (packet.subject, other) if packet.subject.said_before(other) else (other, packet.subject)
        prompt = CONFIRM.format(review_id=packet.review_id, earlier=_statement(first), new=_statement(then))
        answer = conversation.fresh().say(prompt)
        data = find_json_object(answer, lambda d: isinstance(d.get("changes"), bool))
        if data is None:
            raise UnparseableVerdict(f"no changes answer from reviewer: {answer[:300]!r}")
        if not data["changes"]:
            log.info("quote check: dropped a flag the confirmation did not uphold: %s", data.get("reason"))
        return data["changes"]

    @staticmethod
    def _read(answer: str, batch: list[str]) -> dict[str, str]:
        data = find_json_object(answer, lambda d: isinstance(d.get("changed"), list))
        if data is None:
            raise UnparseableVerdict(f"no changed-quotes list from reviewer: {answer[:300]!r}")
        found = {}
        for item in data["changed"]:
            label = str(item.get("quote", "")).strip() if isinstance(item, dict) else ""
            if label not in batch:
                log.warning("quote check: ignoring %r, not a quote of this batch", item)
                continue
            found[label] = str(item.get("reason") or "").strip()
        return found
