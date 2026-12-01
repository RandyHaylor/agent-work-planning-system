"""element_subjects (private): what an element or supersede review is about, read from the project's argument: the
element's statement, the references in its evidence scope, the claims it relies on, its GSN type and its neighbours. The ledger builds the
packet from it. A content element's type was chosen by its writer, so the reviewer judges it; a node's Goal is a Goal
by design (every node is one), so its type is not put to the reviewer."""
from __future__ import annotations

from assurance_case import AssuranceCase, Element
from planning_system.server.domain.content_review import ReviewSubject

from .element_fingerprint import split_key
from .evidence_scope import CHECK_ARGUMENT, check_for, context_lines, evidence_in_scope, relied_on_claims


class ElementSubjects:
    def __init__(self, arguments, tree):
        """arguments: node_argument.NodeArgument."""
        self._arguments, self._tree = arguments, tree

    def __call__(self, record) -> ReviewSubject:
        node = self._tree.get(record.node_id)
        project_id, element_id = split_key(record.content_reference_id)
        argument = self._arguments.argument(project_id)
        if not argument.has(element_id):     # closed since the record was opened; its reviews are superseded
            return ReviewSubject(node.title, node.context_summary, "", (), element_id,
                                 structure="(element no longer in the argument)")
        element = argument.case.element(element_id)
        check = check_for(argument.case, element)
        return ReviewSubject(node.title, node.context_summary, element.statement,
                             evidence_in_scope(argument.case, element), element.identifier,
                             element.element_type.value, describe_neighbours(argument.case, element),
                             judge_type=not argument.is_node_goal(element_id),
                             relies_on=relied_on_claims(argument.case, element), check=check,
                             context=context_lines(argument.case, element) if check == CHECK_ARGUMENT else ())


def describe_neighbours(case: AssuranceCase, element: Element) -> str:
    lines = []
    if element.undeveloped:
        lines.append("undeveloped (nothing supports it yet)")
    if element.defeated:
        lines.append("defeated")
    for label, others in (("supports", case.supports(element.identifier)),
                          ("supported by", case.supported_by(element.identifier)),
                          ("in context of", case.in_context_of(element.identifier)),
                          ("challenged by", case.challenges_to(element.identifier))):
        lines += [f"{label}: {o.identifier} ({o.element_type.value}) {o.statement}" for o in others]
    return "\n".join(lines)
