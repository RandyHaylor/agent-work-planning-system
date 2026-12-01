"""The gap check before a task starts (roadmap step 12; user: "Yes, add a gap check"). The reviewer is shown the
worker brief of a task (exactly what the worker will be shown) and judges whether the work can be done from it alone,
and what is missing. The concept it comes from: tasks get "what they need to know - FILLING IN ALL GAPS AND QUESTIONS
THEY MIGHT HAVE - but NOT GIVE THEM ANYTHING THEY DONT NEED".

Two strategies, picked by the reviewer profile's granularity like element reviews:
- GapQuestionChain (per_sentence; the local model): one fixed yes/no question per turn; each "no" is one gap,
  "<topic>: <reason>".
- BulkGapCheck (bulk): one turn, answered {"complete": true|false, "gaps": [...]}.
AGENT INTERPRETATION: the five questions (what to produce, where, names/interfaces/data shapes, how to check it is
done, nothing left to ask or guess); how to do the job is the worker's craft, never a gap."""
from __future__ import annotations

from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .review_turns import read_yes_no
from .types import ReviewPacket, UnparseableVerdict, Verdict
from .verdict_parser import find_json_object

GAP_QUESTIONS = (
    ("what", "Does the brief say exactly what the job must produce?"),
    ("where", "Does the brief say where the work goes (which repository, files, folders or modules)?"),
    ("interfaces", "Does the brief give every name, interface and data shape the work must use or expose?"),
    ("done", "Does the brief say how to check that the job is done (a test command or an acceptance check)?"),
    ("questions", "Could a worker do the job from this brief alone, without asking anyone or guessing anything "
                  "the job depends on?"),
)

_RULES = ("Judge only what the worker must be told to do this one job. How to do it (tools, language idioms, internal "
          "structure, its own tests) is the worker's craft and is never a gap. Details about other people's work are "
          "not gaps either.")

_LEAD = ("NEW REVIEW {review_id}. Ignore every earlier review in this session.\n"
         "GAP CHECK. Below is everything a worker will be shown about its task before it starts. " + _RULES +
         "\n\nTASK BRIEF:\n<<<\n{brief}\n>>>\n")


def _chain_turn(packet: ReviewPacket, question: str, first: bool) -> str:
    lead = _LEAD.format(review_id=packet.review_id, brief=packet.claim_text) + \
        "I will ask yes/no questions about this brief, one at a time.\n" if first else ""
    return lead + f'{question}\nReply with exactly {{"answer": "yes"|"no", "reason": "<=15 words"}}.'


def _verdict(gaps: list[str]) -> Verdict:
    if not gaps:
        return Verdict(True, "the work can be done from the task node alone")
    return Verdict(False, f"{len(gaps)} gaps: " + "; ".join(gaps), None, tuple(gaps))


class GapQuestionChain(ReviewMethod):

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        gaps = []
        for number, (topic, question) in enumerate(GAP_QUESTIONS):
            answer = read_yes_no(conversation.say(_chain_turn(packet, question, number == 0)))
            if not answer.yes:
                gaps.append(f"{topic}: {answer.reason or question}")
        return _verdict(gaps)


class BulkGapCheck(ReviewMethod):

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        points = "\n".join(f"- {topic}: {question}" for topic, question in GAP_QUESTIONS)
        prompt = (_LEAD.format(review_id=packet.review_id, brief=packet.claim_text) +
                  f"Check the brief on each point:\n{points}\n"
                  "List every gap: something the worker would have to ask or guess. Reply with exactly one JSON "
                  'object: {"complete": true|false, "gaps": ["<topic>: <what is missing, <=20 words>"]} '
                  "(an empty list when complete).")
        data = find_json_object(conversation.say(prompt),
                                lambda d: isinstance(d.get("complete"), bool) and isinstance(d.get("gaps"), list))
        if data is None:
            raise UnparseableVerdict("no gap list from reviewer")
        gaps = [str(gap).strip() for gap in data["gaps"] if str(gap).strip()]
        if not data["complete"] and not gaps:
            gaps = ["questions: the reviewer found the brief incomplete but named no gap"]
        return _verdict(gaps)
