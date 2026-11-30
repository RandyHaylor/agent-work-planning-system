"""wiring: builds the node argument, the review ledger and verification together over one transaction's stores. The
ledger needs the element subject reader and every citation in a project; verification needs the ledger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from planning_system.server.domain.case_quotes import ElementCitationStoragePort, QuoteReferenceProvider
from planning_system.server.domain.node_argument import ArgumentLinkStoragePort, NodeArgumentService

from .case_verification import CaseVerificationService
from .element_subjects import ElementSubjects


@dataclass(frozen=True)
class VerifiedArgument:
    argument: NodeArgumentService
    reviews: object                       # the ReviewLedger
    verification: CaseVerificationService
    quotes: QuoteReferenceProvider        # reads an element's references with their quotes loaded


class _ProjectCitationIndex:
    """Lets the citation index be handed to the ledger before verification (which needs the ledger) exists."""
    verification = None

    def project_citations(self, tree, project_id):
        found = list(tree.project_citations(project_id))
        return found + (self.verification.project_citations(project_id) if self.verification else [])


def verified_argument(links: ArgumentLinkStoragePort, citations: ElementCitationStoragePort, references, tree,
                      make_ledger: Callable) -> VerifiedArgument:
    """make_ledger(subjects=..., project_citations=...) -> a ReviewLedger."""
    argument = NodeArgumentService(tree, references, links)
    handle = _ProjectCitationIndex()
    ledger = make_ledger(subjects=ElementSubjects(argument, tree),
                         project_citations=lambda project_id: handle.project_citations(tree, project_id))
    handle.verification = CaseVerificationService(argument, citations, ledger, tree)
    return VerifiedArgument(argument, ledger, handle.verification, QuoteReferenceProvider(references))
