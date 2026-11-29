"""The stored form of a case: one JSON document (build log #107), validated against case.schema.json both ways.
Relationships are stored on their source element (gsn2x style: supportedBy / inContextOf / challenges lists)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from ..errors import IllFormedCase
from ..model import AssuranceCase, Element, ElementType, Reference, Relationship, RelationshipType, Selector
from ..well_formedness import check_case

SCHEMA_PATH = Path(__file__).with_name("case.schema.json")
_LIST_KEYS = {RelationshipType.SUPPORTED_BY: "supportedBy", RelationshipType.IN_CONTEXT_OF: "inContextOf",
              RelationshipType.CHALLENGES: "challenges"}


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))


def validate_document(document: dict) -> None:
    errors = sorted(_validator().iter_errors(document), key=lambda e: list(e.path))
    if errors:
        where = "/".join(str(p) for p in errors[0].path) or "(document)"
        raise IllFormedCase(f"case document breaks the schema at {where}: {errors[0].message}")


def reference_to_dict(reference: Reference) -> dict:
    """A reference in the document's JSON form: {"source": IRI, "selector": {"type", "value", "conformsTo"?}?}."""
    found: dict = {"source": reference.source}
    if reference.selector is not None:
        selector = {"type": reference.selector.type, "value": reference.selector.value}
        if reference.selector.conforms_to is not None:
            selector["conformsTo"] = reference.selector.conforms_to
        found["selector"] = selector
    return found


def reference_from_dict(data: dict) -> Reference:
    """A reference from its JSON form, checked against the schema's reference definition."""
    errors = sorted(_reference_validator().iter_errors(data), key=lambda e: list(e.path))
    if errors:
        raise IllFormedCase(f"not a reference: {errors[0].message}")
    return _reference(data)


def _reference(data: dict) -> Reference:
    selector = data.get("selector")
    return Reference(data["source"], Selector(selector["type"], selector["value"], selector.get("conformsTo"))
                     if selector else None)


@lru_cache(maxsize=1)
def _reference_validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text())
    return Draft202012Validator({**schema["$defs"]["reference"], "$defs": schema["$defs"]})


def case_to_document(case: AssuranceCase) -> dict:
    elements = {e.identifier: _element_entry(case, e) for e in case.elements}
    document = {"id": case.identifier, "subject": case.subject, "elements": elements}
    validate_document(document)
    return document


def case_from_document(document: dict) -> AssuranceCase:
    validate_document(document)
    elements, relationships = [], []
    for identifier, entry in document["elements"].items():
        elements.append(Element(identifier, ElementType(entry["type"]), entry["statement"],
                                tuple(_reference(r) for r in entry.get("references", ())),
                                bool(entry.get("undeveloped")), bool(entry.get("defeated"))))
        for kind, key in _LIST_KEYS.items():
            relationships.extend(Relationship(kind, identifier, target) for target in entry.get(key, ()))
    case = AssuranceCase(document["id"], document["subject"], tuple(elements), tuple(relationships))
    check_case(case)
    return case


def _element_entry(case: AssuranceCase, element: Element) -> dict:
    entry = {"type": element.element_type.value, "statement": element.statement}
    if element.references:
        entry["references"] = [reference_to_dict(r) for r in element.references]
    if element.undeveloped:
        entry["undeveloped"] = True
    if element.defeated:
        entry["defeated"] = True
    for kind, key in _LIST_KEYS.items():
        targets = [r.target for r in case.relationships if r.relationship_type == kind
                   and r.source == element.identifier]
        if targets:
            entry[key] = targets
    return entry
