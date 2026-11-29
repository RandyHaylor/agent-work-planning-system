"""element_packet_builder (private): one case_element review record -> the packet a reviewer gets: the element's
statement as the claim, its GSN type, its neighbours in the case, and every quote in its evidence scope resolved and
inlined (a superseded reference is read at its newest version)."""
from __future__ import annotations

from assurance_case import AssuranceCase, AssuranceCases, CaseError, Element
from planning_system.server.domain.content_review import TARGET_CASE_ELEMENT, ReviewPacket, resolve_citation

from .element_fingerprint import split_key
from .evidence_scope import evidence_in_scope


class ElementPacketBuilder:
    def __init__(self, cases: AssuranceCases, references, tree):
        self._cases, self._references, self._tree = cases, references, tree

    def build(self, record) -> ReviewPacket:
        node = self._tree.get(record.node_id)
        case_id, element_id = split_key(record.content_reference_id)
        try:
            case = self._cases.get(case_id)
            element = case.element(element_id)
        except CaseError:                    # removed since the record was opened; its review is superseded
            return ReviewPacket(record.id, node.title, node.context_summary, "", (), TARGET_CASE_ELEMENT,
                                element_id=element_id, structure="(element no longer in the case)")
        citations = tuple(resolve_citation(self._references, c) for c in evidence_in_scope(case, element))
        return ReviewPacket(record.id, node.title, node.context_summary, element.statement, citations,
                            TARGET_CASE_ELEMENT, element_id=element.identifier,
                            element_type=element.element_type.value, structure=describe_neighbours(case, element))


def describe_neighbours(case: AssuranceCase, element: Element) -> str:
    lines = []
    if element.undeveloped:
        lines.append("marked undeveloped (its argument is not yet developed)")
    if element.defeated:
        lines.append("marked defeated")
    if element.reference:
        lines.append(f"reference: {element.reference}")
    for label, others in (("supports", case.supports(element.identifier)),
                          ("supported by", case.supported_by(element.identifier)),
                          ("in context of", case.in_context_of(element.identifier)),
                          ("challenged by", case.challenges_to(element.identifier))):
        lines += [f"{label}: {o.identifier} ({o.element_type.value}) {o.statement}" for o in others]
    return "\n".join(lines)
