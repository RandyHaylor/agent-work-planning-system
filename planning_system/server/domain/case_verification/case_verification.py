"""CaseVerificationService: verification of the project's GSN argument (the node tree) over the review ledger (build
log #106, #124). User 2026-11-29: "verification would happen by referencing that tool from outside"; "Draft, then
submit": a node's parts are drafts while it is built; submitting the node reviews every draft part once.
Every part is reviewed alike: no type, flag or label the writer sets exempts it. Which elements cite a quote is read
from the citation list kept beside the elements (build log #120)."""
from __future__ import annotations

from planning_system.server.domain.case_quotes import citation_of, element_citations
from planning_system.server.domain.content_review import GATING_KINDS, SUPERSEDED, TARGET_ELEMENT, JudgedSubject
from planning_system.server.domain.project_tree import ABANDONED, REVIEW, ProjectCitation
from planning_system.server.domain.references import format_citation

from .element_fingerprint import element_key, fingerprint, split_key
from .evidence_scope import context_ids, directly_supported_ids, evidence_in_scope
from .evidence_switches import EvidenceCheckSwitches
from .interface import CaseVerification
from .types import UNREVIEWED, ElementStatus, PartHistory, ReviewHistoryEntry

SUBMITTED = "submitted"                          # why a review was opened (build log #143)
CHANGED = "changed since its last review"


class CaseVerificationService(CaseVerification):
    def __init__(self, arguments, citations, reviews, tree, switches: EvidenceCheckSwitches = EvidenceCheckSwitches(),
                 origin_of=lambda reference: None):
        """arguments: node_argument.NodeArgument; citations: case_quotes.ElementCitationStoragePort; switches: which
        evidence checks are on (config, build log #144); origin_of: a case reference -> its stored origin."""
        self._arguments, self._citations, self._reviews, self._tree = arguments, citations, reviews, tree
        self._switches, self._origin_of = switches, origin_of

    def submit(self, project_id, node_id):
        argument = self._arguments.argument(project_id)
        opened = []
        for part in argument.parts(node_id):
            if self._latest(project_id, part.identifier, fingerprint(part)) is None:
                because = CHANGED if self._gating(project_id, part.identifier) else SUBMITTED
                opened.append(self._open(argument, node_id, part, because))
        return opened + self._re_review_reliant(project_id, node_id, argument, opened)

    def _open(self, argument, node_id, element, because):
        """Supersedes the element's older reviews and opens one; skipped at once when its check is off in config."""
        key = element_key(argument.project_id, element.identifier)
        self._reviews.supersede_for(key)
        record = self._reviews.open_element(argument.project_id, node_id, key, fingerprint(element),
                                            judged(element, because))
        off = self._switches.switched_off(argument.case, element, self._origin_of)
        return record if off is None else self._reviews.skip(record.id, off)

    def _re_review_reliant(self, project_id, node_id, argument, opened):
        """Re-review on submit (build log #131, #134, #136, #143): each submitted, non-draft element of this node or of
        its direct parent node with a part this submit opened in its direct scope (SupportedBy it) or in its context
        (a Context / Assumption / Justification InContextOf it) is reviewed again, once: elements this submit already
        opened are skipped. Only parts whose own text changed count as a change; a re-review does not spread further,
        and ancestors further up are not reviewed."""
        opened_ids = [split_key(r.content_reference_id)[1] for r in opened]
        parent_id = self._tree.get(node_id).parent_id
        reopened = []
        for owner in (node_id,) if parent_id is None else (node_id, parent_id):
            for element in argument.parts(owner):
                under = [i for i in opened_ids if i in directly_supported_ids(argument.case, element)]
                context = [i for i in opened_ids if i in context_ids(argument.case, element)]
                if (element.identifier in opened_ids or not (under or context)
                        or self._latest(project_id, element.identifier, fingerprint(element)) is None):
                    continue
                reopened.append(self._open(argument, owner, element, re_review_because(under, context)))
        return reopened

    def rename(self, project_id, old_id, new_id):
        self._reviews.rekey(element_key(project_id, old_id), element_key(project_id, new_id))
        self._citations.replace(project_id, old_id, [])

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

    def history(self, project_id, element_id):
        return tuple(_entry(r) for r in self._reviews.for_item(element_key(project_id, element_id))
                     if r.target_kind in GATING_KINDS)

    def node_histories(self, node_id):
        ancestors = self._tree.ancestors(node_id)
        project_id = ancestors[0].id if ancestors else node_id
        argument = self._arguments.argument(project_id)
        return tuple(PartHistory(f"{part.identifier} {part.element_type.value}",
                                 self.history(project_id, part.identifier)) for part in argument.parts(node_id))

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
                because = f"{old_reference_id} was superseded by {new_reference_id}"
                opened.append(self._reviews.open_supersede(project_id, argument.node_of(element.identifier),
                                                           element_key(project_id, element.identifier),
                                                           old_reference_id, new_reference_id,
                                                           judged(element, because)))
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

    def _gating(self, project_id, element_id):
        """Every element or supersede review the part ever had, superseded ones included."""
        return [r for r in self._reviews.for_item(element_key(project_id, element_id))
                if r.target_kind in GATING_KINDS]

    def _latest_gating(self, project_id, element_id):
        """The latest live element or supersede review of the part: what it shows."""
        live = self._live(project_id, element_id, GATING_KINDS)
        return live[-1] if live else None

    def _live(self, project_id, element_id, kinds):
        return [r for r in self._reviews.for_item(element_key(project_id, element_id))
                if r.status != SUPERSEDED and r.target_kind in kinds]


def judged(element, because: str) -> JudgedSubject:
    """What a review of the element judges, as written now (build log #138); references as citations "[ref:a-b]";
    because: why it is opened (#143)."""
    return JudgedSubject(element.statement, tuple(format_citation(citation_of(r)) for r in element.references),
                         because)


def re_review_because(under: list[str], context: list[str]) -> str:
    """'re-review: Sn1 (under it) and C1 (its context) changed'."""
    changed = [f"{i} (under it)" for i in under] + [f"{i} (its context)" for i in context]
    listed = changed[0] if len(changed) == 1 else ", ".join(changed[:-1]) + " and " + changed[-1]
    return f"re-review: {listed} changed"


def _entry(record) -> ReviewHistoryEntry:
    superseded = record.status == SUPERSEDED
    return ReviewHistoryEntry(record.id, record.target_kind, record.verdict or record.status, superseded,
                              record.reason, record.judged_statement, tuple(record.judged_references),
                              record.created_at, record.decided_at, record.override_note, record.because)
