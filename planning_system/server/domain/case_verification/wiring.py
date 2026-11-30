"""wiring: builds the review ledger together with case verification over one transaction's stores. The cases are
opened with our quote provider injected (reading a case loads its quotes). The ledger needs the case_element packet
builder and every citation in a project's cases; verification needs the ledger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from assurance_case import AssuranceCases, CaseStore
from planning_system.server.domain.case_quotes import (CaseCitationStoragePort, CitationListedCaseStore,
                                                       QuoteReferenceProvider)
from planning_system.server.domain.content_review import TARGET_CASE_ELEMENT

from .case_verification import CaseVerificationService
from .element_packet_builder import ElementPacketBuilder


@dataclass(frozen=True)
class VerifiedCases:
    cases: AssuranceCases
    reviews: object                       # the ReviewLedger
    verification: CaseVerificationService


class _ProjectCitationIndex:
    """Lets the citation index be handed to the ledger before verification (which needs the ledger) exists."""
    verification = None

    def project_citations(self, tree, project_id):
        found = list(tree.project_citations(project_id))
        return found + (self.verification.project_citations(project_id) if self.verification else [])


def verified_cases(case_store: CaseStore, case_citations: CaseCitationStoragePort, references, tree,
                   make_ledger: Callable) -> VerifiedCases:
    """make_ledger(extra_packet_builders=..., project_citations=...) -> a ReviewLedger. Every case save also
    rewrites the case's citation list (build log #120), which verification reads."""
    quotes = QuoteReferenceProvider(references)
    cases = AssuranceCases(CitationListedCaseStore(case_store, case_citations), references=quotes)
    handle = _ProjectCitationIndex()
    ledger = make_ledger(extra_packet_builders={TARGET_CASE_ELEMENT: ElementPacketBuilder(cases, quotes,
                                                                                          tree).build},
                         project_citations=lambda project_id: handle.project_citations(tree, project_id))
    handle.verification = CaseVerificationService(cases, case_citations, ledger, tree)
    return VerifiedCases(cases, ledger, handle.verification)
