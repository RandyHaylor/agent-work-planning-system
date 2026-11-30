"""CaseVerificationService: verification of node assurance cases over the review ledger (build log #106).
User 2026-11-29: "I don't wanna fake functionality for verification inside that tool; verification would happen by
referencing that tool from outside"; "The verification is a wrapper layer around [the tool]."
Every element is reviewed alike: no type, flag or label the writer sets exempts it. Which elements cite a quote is
read from the citation list kept beside the cases (build log #120), not by scanning case documents."""
from __future__ import annotations

from typing import Optional

from assurance_case import AssuranceCase, AssuranceCases
from planning_system.server.domain.content_review import SUPERSEDED
from planning_system.server.domain.project_tree import ProjectCitation

from .element_fingerprint import element_key, fingerprint
from .evidence_scope import evidence_in_scope
from .interface import CaseVerification
from .types import UNREVIEWED, ElementStatus


def case_subject(node_id: int) -> str:
    """The subject a node's assurance case is filed under."""
    return f"node:{node_id}"


class CaseVerificationService(CaseVerification):
    def __init__(self, cases: AssuranceCases, citations, reviews, tree):
        """citations: the CaseCitationStoragePort the cases' saves keep up to date."""
        self._cases, self._citations, self._reviews, self._tree = cases, citations, reviews, tree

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
        """Every element with the reference in its evidence scope, in the cases whose elements cite it."""
        nodes = self._project_subjects(project_id)
        opened = []
        for case_id in dict.fromkeys(r.case_id for r in self._citations.citing(reference_id) if r.subject in nodes):
            case = self._cases.get(case_id)
            for element in case.elements:
                if any(c.reference_id == reference_id for c in evidence_in_scope(case, element)):
                    opened.append(self._reopen(project_id, nodes[case.subject], case, element))
        return opened

    def project_citations(self, project_id):
        nodes = self._project_subjects(project_id)
        return [ProjectCitation(nodes[r.subject], f"{r.case_id}#{r.element_id}", frozenset(), r.citation)
                for r in self._citations.for_subjects(nodes)]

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

    def _project_subjects(self, project_id) -> dict[str, int]:
        """The case subject of every node in the project -> the node's id."""
        return {case_subject(node.id): node.id for node in self._tree.list_nodes(project_id)}

    @staticmethod
    def _removed(before: Optional[AssuranceCase], after: AssuranceCase) -> list[str]:
        if before is None:
            return []
        kept = {e.identifier for e in after.elements}
        return [e.identifier for e in before.elements if e.identifier not in kept]
