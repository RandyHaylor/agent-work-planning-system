"""EvidenceCheckSwitches: the config switches for the evidence check of Solutions (roadmap step 6, build log #144).
User 2026-12-01: "Keep both switches"; 2026-11-28: "The citation reviews for web or user - either can be disabled in
config too but default is both enabled." One switch turns off the evidence check for Solutions citing user quotes, the
other for Solutions citing documents; both are on by default. The argument check always runs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from assurance_case import AssuranceCase, Element, ElementType, Reference
from planning_system.server.domain.references import ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE

from .evidence_scope import CHECK_EVIDENCE, check_for

USER_ORIGINS = frozenset({ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE})
USER_QUOTES_OFF = "evidence check of Solutions citing user quotes is off in config"
DOCUMENTS_OFF = "evidence check of Solutions citing documents is off in config"


@dataclass(frozen=True)
class EvidenceCheckSwitches:
    user_quotes: bool = True
    documents: bool = True

    def switched_off(self, case: AssuranceCase, element: Element,
                     origin_of: Callable[[Reference], Optional[str]]) -> Optional[str]:
        """Why the element's review is skipped, or None when it is reviewed. Only a Solution on the evidence check
        whose references are all user quotes, or all documents, is ever skipped (agent interpretation: a Solution
        citing both kinds is reviewed unless both switches are off)."""
        if (element.element_type != ElementType.SOLUTION or not element.references
                or check_for(case, element) != CHECK_EVIDENCE):
            return None
        user = [origin_of(r) in USER_ORIGINS for r in element.references]
        if all(user) and not self.user_quotes:
            return USER_QUOTES_OFF
        if not any(user) and not self.documents:
            return DOCUMENTS_OFF
        if not self.user_quotes and not self.documents:
            return f"{USER_QUOTES_OFF}; {DOCUMENTS_OFF}"
        return None
