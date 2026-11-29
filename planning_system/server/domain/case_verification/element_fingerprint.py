"""element_fingerprint (private): what a verdict about one element was given for. Any change to the element's type,
statement, flags or the references in its evidence scope gives a new fingerprint, so the element is reviewed again."""
from __future__ import annotations

import hashlib
import json

from assurance_case import AssuranceCase, Element

from .evidence_scope import evidence_references


def fingerprint(case: AssuranceCase, element: Element) -> str:
    evidence = sorted(r.locator() for r in evidence_references(case, element))
    material = [element.element_type.value, element.statement, element.undeveloped, element.defeated, evidence]
    return hashlib.sha256(json.dumps(material).encode()).hexdigest()[:16]


def element_key(case: AssuranceCase, element_id: str) -> str:
    """How the review ledger names an element: "<case id>#<element id>"."""
    return f"{case.identifier}#{element_id}"


def split_key(key: str) -> tuple[str, str]:
    case_id, _, element_id = key.partition("#")
    return case_id, element_id
