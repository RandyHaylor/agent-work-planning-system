"""CaseVerificationService: verification of node assurance cases over the review ledger (build log #106).
User 2026-11-29: "I don't wanna fake functionality for verification inside that tool; verification would happen by
referencing that tool from outside"; "The verification is a wrapper layer around [the tool]."
Every element is reviewed alike: no type, flag or label the writer sets exempts it."""
from __future__ import annotations

from typing import Optional

from assurance_case import AssuranceCase, AssuranceCases
from planning_system.server.domain.content_review import SUPERSEDED
from planning_system.server.domain.project_tree import ProjectCitation

from .element_fingerprint import element_key, fingerprint
from .evidence_scope import evidence_in_scope, own_citations
from .interface import CaseVerification
from .types import UNREVIEWED, ElementStatus


def case_subject(node_id: int) -> str:
    """The subject a node's assurance case is filed under."""
    return f"node:{node_id}"


class CaseVerificationService(CaseVerification):
    def __init__(self, cases: AssuranceCases, reviews, tree):
        self._cases, self._reviews, self._tree = cases, reviews, tree

    def sync(self, project_id, node_id, before, after):
        opened = []
        for element in after.elements:
            if self._current_review(after, element) is None:
                opened.append(self._reopen(project_id, node_id, after, element))
        for removed in self._removed(before, after):
            self._reviews.supersede_for(element_key(after, removed))
        return opened

    def statuses(self, case):
        found = {}
        for element in case.elements:
            record = self._current_review(case, element)
            found[element.identifier] = (ElementStatus(element.identifier, record.status, record.id, record.reason)
                                         if record else ElementStatus(element.identifier, UNREVIEWED))
        return found

    def reverify_citing(self, project_id, reference_id):
        opened = []
        for node_id, case in self._project_cases(project_id):
            for element in case.elements:
                if any(c.reference_id == reference_id for c in evidence_in_scope(case, element)):
                    opened.append(self._reopen(project_id, node_id, case, element))
        return opened

    def project_citations(self, project_id):
        return [ProjectCitation(node_id, element_key(case, element.identifier), frozenset(), citation)
                for node_id, case in self._project_cases(project_id)
                for element in case.elements for citation in own_citations(element)]

    def _reopen(self, project_id, node_id, case, element):
        key = element_key(case, element.identifier)
        self._reviews.supersede_for(key)
        return self._reviews.open_case_element(project_id, node_id, key, fingerprint(case, element))

    def _current_review(self, case, element):
        """The latest live review opened for the element exactly as it stands; None when there is none."""
        live = [r for r in self._reviews.for_item(element_key(case, element.identifier)) if r.status != SUPERSEDED]
        if live and live[-1].subject_version == fingerprint(case, element):
            return live[-1]
        return None

    def _project_cases(self, project_id):
        for node in self._tree.list_nodes(project_id):
            case = self._cases.for_subject(case_subject(node.id))
            if case is not None:
                yield node.id, case

    @staticmethod
    def _removed(before: Optional[AssuranceCase], after: AssuranceCase) -> list[str]:
        if before is None:
            return []
        kept = {e.identifier for e in after.elements}
        return [e.identifier for e in before.elements if e.identifier not in kept]
