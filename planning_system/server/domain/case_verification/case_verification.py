"""CaseVerificationService: verification of the project's GSN argument (the node tree) over the review ledger (build
log #106, #124). User 2026-11-29: "verification would happen by referencing that tool from outside"; "Draft, then
submit": a node's parts are drafts while it is built; submitting the node reviews every draft part once.
Every part is reviewed alike: no type, flag or label the writer sets exempts it. Which elements cite a quote is read
from the citation list kept beside the elements (build log #120)."""
from __future__ import annotations

from planning_system.server.domain.case_quotes import element_citations
from planning_system.server.domain.content_review import GATING_KINDS, SUPERSEDED, TARGET_ELEMENT
from planning_system.server.domain.project_tree import ABANDONED, REVIEW, ProjectCitation

from .element_fingerprint import element_key, fingerprint, split_key
from .evidence_scope import directly_supported_ids, evidence_in_scope
from .interface import CaseVerification
from .types import UNREVIEWED, ElementStatus


class CaseVerificationService(CaseVerification):
    def __init__(self, arguments, citations, reviews, tree):
        """arguments: node_argument.NodeArgument; citations: case_quotes.ElementCitationStoragePort."""
        self._arguments, self._citations, self._reviews, self._tree = arguments, citations, reviews, tree

    def submit(self, project_id, node_id):
        argument = self._arguments.argument(project_id)
        opened = []
        for part in argument.parts(node_id):
            if self._latest(project_id, part.identifier, fingerprint(part)) is None:
                key = element_key(project_id, part.identifier)
                self._reviews.supersede_for(key)
                opened.append(self._reviews.open_element(project_id, node_id, key, fingerprint(part)))
        return opened + self._re_review_parent(project_id, node_id, argument, opened)

    def _re_review_parent(self, project_id, node_id, argument, opened):
        """Re-review on child submit (build log #131, #134): each submitted, non-draft element of the direct parent
        node with a part this submit opened in its direct scope (the child's Goal under the parent's Goal or under
        a Strategy of the parent node) is reviewed again. Ancestors further up are not."""
        parent_id = self._tree.get(node_id).parent_id
        if parent_id is None:
            return []
        opened_ids = {split_key(r.content_reference_id)[1] for r in opened}
        reopened = []
        for element in argument.parts(parent_id):
            if (self._latest(project_id, element.identifier, fingerprint(element)) is None
                    or not opened_ids & directly_supported_ids(argument.case, element)):
                continue
            key = element_key(project_id, element.identifier)
            self._reviews.supersede_for(key)
            reopened.append(self._reviews.open_element(project_id, parent_id, key, fingerprint(element)))
        return reopened

    def statuses(self, argument):
        found = {}
        for element in argument.case.elements:
            submitted = self._latest(argument.project_id, element.identifier)
            draft = submitted is None or submitted.subject_version != fingerprint(element)
            shown = self._latest_gating(argument.project_id, element.identifier)
            found[element.identifier] = (
                ElementStatus(element.identifier, shown.status, shown.id, shown.reason, draft) if shown
                else ElementStatus(element.identifier, UNREVIEWED, draft=draft))
        return found

    def draft_nodes(self, project_id):
        argument = self._arguments.argument(project_id)
        statuses = self.statuses(argument)
        drafts = []
        for node in self._tree.list_nodes(project_id):
            if node.state == ABANDONED or REVIEW in node.labels:
                continue
            if any(statuses[part.identifier].draft for part in argument.parts(node.id)):
                drafts.append(node.id)
        return drafts

    def record_citations(self, project_id, node_id, element):
        self._citations.replace(project_id, element.element_id,
                                element_citations(project_id, node_id, element.element_id, element.references))

    def forget(self, project_id, element_id):
        self._citations.replace(project_id, element_id, [])
        self._reviews.supersede_for(element_key(project_id, element_id))

    def reverify_citing(self, project_id, old_reference_id, new_reference_id):
        if not any(row.project_id == project_id for row in self._citations.citing(old_reference_id)):
            return []
        argument = self._arguments.argument(project_id)
        opened = []
        for element in argument.case.elements:
            submitted = self._latest(project_id, element.identifier) is not None
            if submitted and any(c.reference_id == old_reference_id for c in evidence_in_scope(argument.case,
                                                                                            element)):
                opened.append(self._reviews.open_supersede(project_id, argument.node_of(element.identifier),
                                                           element_key(project_id, element.identifier),
                                                           old_reference_id, new_reference_id))
        return opened

    def project_citations(self, project_id):
        return [ProjectCitation(row.node_id, element_key(project_id, row.element_id), frozenset(), row.citation)
                for row in self._citations.for_project(project_id)]

    def _latest(self, project_id, element_id, version=None):
        """The latest live element review of the part (of exactly that version when one is given); None if none."""
        live = self._live(project_id, element_id, (TARGET_ELEMENT,))
        if not live or (version is not None and live[-1].subject_version != version):
            return None
        return live[-1]

    def _latest_gating(self, project_id, element_id):
        """The latest live element or supersede review of the part: what it shows."""
        live = self._live(project_id, element_id, GATING_KINDS)
        return live[-1] if live else None

    def _live(self, project_id, element_id, kinds):
        return [r for r in self._reviews.for_item(element_key(project_id, element_id))
                if r.status != SUPERSEDED and r.target_kind in kinds]
