"""ReviewByKind: routes a packet to the method for what the review is about. Content packets go to the
configured granularity (per_sentence or bulk); supersede reviews and quote checks to their one-call checks
(build log #100), whatever the granularity. A GSN case element gets the content method on its statement, then
the GSN type question (build log #106)."""
from __future__ import annotations

from typing import Optional

from .element_type_check import ElementTypeCheck
from .quote_check import QuoteCheck
from .review_conversation import ReviewConversation
from .review_method import ReviewMethod
from .supersede_review import SupersedeReview
from .types import KIND_CASE_ELEMENT, KIND_QUOTE_CHECK, KIND_SUPERSEDE, ReviewPacket, Verdict


class ReviewByKind(ReviewMethod):

    def __init__(self, content_method: ReviewMethod, supersede_method: Optional[ReviewMethod] = None,
                 quote_check_method: Optional[ReviewMethod] = None):
        self._content_method = content_method
        self._by_kind = {KIND_SUPERSEDE: supersede_method or SupersedeReview(),
                         KIND_QUOTE_CHECK: quote_check_method or QuoteCheck(),
                         KIND_CASE_ELEMENT: ElementTypeCheck(content_method)}

    def run(self, packet: ReviewPacket, conversation: ReviewConversation) -> Verdict:
        return self._by_kind.get(packet.kind, self._content_method).run(packet, conversation)
