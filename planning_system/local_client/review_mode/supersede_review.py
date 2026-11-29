"""SupersedeReview (build log #100): an item cites a reference that a newer one has superseded; does the claim still
hold? One turn either way.
- Document (the packet has comparisons and the whole newer copy): the claim, the old cited lines, the diff-matched
  lines in the newer copy AND the whole newer copy; a deprecation or warning about the claimed thing counts as no
  longer supported (experiment prompt P3 in planning/experiments/supersede/run.py, with that rule added).
- User quote (the packet has the newer statement as `subject`): "Given the user's newer statement, does this claim
  still hold? If not, what's wrong?", with the earlier quotes as cited and the newer statement."""
from __future__ import annotations

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .types import ResolvedCitation, ReviewPacket, UnparseableVerdict, Verdict
from .verdict_parser import find_json_object

DOCUMENT = ("NEW REVIEW {review_id}. Ignore every earlier review in this session.\n"
            "A planning claim cited lines of an OLD copy of a reference. A NEW copy of the same source was found. "
            "Decide whether the NEW copy still supports every detail of the claim, and whether the NEW copy looks "
            "like an error, login, loading or placeholder page instead of real content. A deprecation or warning "
            "about the claimed thing in the NEW copy means the claim is no longer supported.\n\n"
            "CLAIM: {claim}\n\nCITED OLD LINES:\n{old_lines}\n\n"
            "THE SAME LINES IN THE NEW COPY (matched by diff):\n{new_lines}\n\nWHOLE NEW COPY:\n{new_copy}\n\n"
            'Reply with exactly one JSON object: {{"still_supported": true|false, "broken_page": true|false, '
            '"reason": "<=15 words"}}')
DELETED = "(every cited line was deleted)"

QUOTE_QUESTION = "Given the user's newer statement, does this claim still hold? If not, what's wrong?"
QUOTE = ("NEW REVIEW {review_id}. Ignore every earlier review in this session.\n"
         "A planning claim cited what the user said earlier. The user has since said something newer that "
         "contradicts or replaces it. " + QUOTE_QUESTION + "\n\n"
         "CLAIM: {claim}\n\nWHAT THE CLAIM CITED (earlier):\n{cited}\n\nTHE USER'S NEWER STATEMENT:\n{newer}\n\n"
         'Reply with exactly one JSON object: {{"still_holds": true|false, "reason": "<=15 words: what is wrong, '
         'or why it still holds"}}')


def _statement(quote: ResolvedCitation) -> str:
    return f'Agent asked: "{quote.pre_text}"\nUser answered: "{quote.quoted_text}"'


class SupersedeReview(ReviewMethod):

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        if packet.subject is not None:
            return self._quote(packet, conversation)
        return self._document(packet, conversation)

    @staticmethod
    def _quote(packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        cited = "\n".join(_statement(c) for c in packet.citations) or "(nothing cited)"
        answer = conversation.say(QUOTE.format(review_id=packet.review_id, claim=packet.claim_text, cited=cited,
                                               newer=_statement(packet.subject)))
        data = find_json_object(answer, lambda d: isinstance(d.get("still_holds"), bool))
        if data is None:
            raise UnparseableVerdict(f"no supersede answer from reviewer: {answer[:300]!r}")
        reason, new = str(data.get("reason") or "").strip(), packet.against_reference_id
        if data["still_holds"]:
            return Verdict(True, f"still holds given the user's newer statement {new}: {reason}")
        return Verdict(False, f"no longer holds given the user's newer statement {new}: {reason}")

    @staticmethod
    def _document(packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        old_lines = "\n".join(c.old_text for c in packet.comparisons) or "(no lines cited)"
        new_lines = "\n".join(c.new_text or DELETED for c in packet.comparisons) or DELETED
        answer = conversation.say(DOCUMENT.format(review_id=packet.review_id, claim=packet.claim_text,
                                                  old_lines=old_lines, new_lines=new_lines,
                                                  new_copy=packet.against_text))
        data = find_json_object(answer, lambda d: isinstance(d.get("still_supported"), bool))
        if data is None:
            raise UnparseableVerdict(f"no supersede answer from reviewer: {answer[:300]!r}")
        reason = str(data.get("reason") or "").strip()
        new = packet.against_reference_id
        if data.get("broken_page") is True:
            return Verdict(False, f"the new copy {new} looks like an error or placeholder page: {reason}")
        if data["still_supported"]:
            return Verdict(True, f"still supported by {new}: {reason}")
        return Verdict(False, f"no longer supported by {new}: {reason}")
