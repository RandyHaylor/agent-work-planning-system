"""GSN structural checks of a whole case. Structure only: whether any claim is true is not this module's
business."""
from __future__ import annotations

from ..errors import IllFormedCase
from ..model import AssuranceCase, ElementType, RelationshipType
from .connection_rules import UNDEVELOPABLE, permitted


def check_case(case: AssuranceCase) -> None:
    """IllFormedCase (or UnknownElement for a relationship end) naming the first broken rule."""
    _check_elements(case)
    _check_relationships(case)
    for kind in (RelationshipType.SUPPORTED_BY, RelationshipType.IN_CONTEXT_OF):
        _check_no_cycle(case, kind)


def _check_elements(case: AssuranceCase) -> None:
    seen = set()
    for element in case.elements:
        if not element.identifier.strip():
            raise IllFormedCase("every element needs an identifier")
        if element.identifier in seen:
            raise IllFormedCase(f"identifier {element.identifier!r} is used twice")
        seen.add(element.identifier)
        if not element.statement.strip():
            raise IllFormedCase(f"{element.identifier} needs a statement")
        if element.element_type == ElementType.SOLUTION and not element.references:
            raise IllFormedCase(f"Solution {element.identifier} needs a reference to its evidence")
        if len(set(element.references)) != len(element.references):
            raise IllFormedCase(f"{element.identifier} lists the same reference twice")
        if any(not r.source.strip() for r in element.references):
            raise IllFormedCase(f"every reference of {element.identifier} needs a source")
        if element.undeveloped and element.element_type not in UNDEVELOPABLE:
            raise IllFormedCase(f"only a Goal or Strategy can be undeveloped; {element.identifier} is a "
                                f"{element.element_type.value}")


def _check_relationships(case: AssuranceCase) -> None:
    for relationship in case.relationships:
        source, target = case.element(relationship.source), case.element(relationship.target)
        if not permitted(relationship.relationship_type, source.element_type, target.element_type):
            raise IllFormedCase(f"GSN does not permit {source.element_type.value} {source.identifier} "
                                f"{relationship.relationship_type.value} {target.element_type.value} "
                                f"{target.identifier}")


def _check_no_cycle(case: AssuranceCase, kind: RelationshipType) -> None:
    edges: dict[str, list[str]] = {}
    for r in case.relationships:
        if r.relationship_type == kind:
            edges.setdefault(r.source, []).append(r.target)
    done, path = set(), []

    def visit(node: str) -> None:
        if node in path:
            raise IllFormedCase(f"{kind.value} cycle: {' -> '.join(path[path.index(node):] + [node])}")
        if node in done:
            return
        path.append(node)
        for target in edges.get(node, ()):
            visit(target)
        path.pop()
        done.add(node)

    for start in list(edges):
        visit(start)
