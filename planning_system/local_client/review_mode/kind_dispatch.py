"""ReviewByKind: routes a packet to the method for what the review is about. A GSN element gets the configured
granularity (per_sentence or bulk) on its statement, then the GSN type question (asked as that granularity asks it,
build log #137) when its writer chose the type (build log #106, #124); supersede reviews and quote checks go to their
one-call checks (build log #100), whatever the granularity; gap checks (roadmap step 12) to the gap check of the
granularity (a yes/no chain unless given the bulk one)."""
from __future__ import annotations

from typing import Optional

from .element_type_check import ElementTypeCheck
from .gsn_type_questions import TypeQuestion
from .quote_check import QuoteCheck
from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .supersede_review import SupersedeReview
from .gap_check import GapQuestionChain
from .types import KIND_ELEMENT, KIND_GAP_CHECK, KIND_QUOTE_CHECK, KIND_SUPERSEDE, ReviewPacket, Verdict


class ReviewByKind(ReviewMethod):

    def __init__(self, content_method: ReviewMethod, supersede_method: Optional[ReviewMethod] = None,
                 quote_check_method: Optional[ReviewMethod] = None, *, type_question: TypeQuestion,
                 gap_check_method: Optional[ReviewMethod] = None):
        self._by_kind = {KIND_ELEMENT: ElementTypeCheck(content_method, type_question),
                         KIND_SUPERSEDE: supersede_method or SupersedeReview(),
                         KIND_QUOTE_CHECK: quote_check_method or QuoteCheck(),
                         KIND_GAP_CHECK: gap_check_method or GapQuestionChain()}

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        return self._by_kind[packet.kind].run(packet, conversation)
