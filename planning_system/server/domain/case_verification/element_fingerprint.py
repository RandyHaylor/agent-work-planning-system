"""element_fingerprint (private): what a submitted part was, so a later change makes it a draft again. A change to its
type, statement or own references gives a new fingerprint (agent interpretation, build log #124: links and evidence
further down the argument do not make a part a draft)."""
from __future__ import annotations

import hashlib
import json

from assurance_case import Element


def fingerprint(element: Element) -> str:
    material = [element.element_type.value, element.statement, sorted(r.locator() for r in element.references)]
    return hashlib.sha256(json.dumps(material).encode()).hexdigest()[:16]


def element_key(project_id: int, element_id: str) -> str:
    """How the review ledger names an element: "<project id>#<element id>"."""
    return f"{project_id}#{element_id}"


def split_key(key: str) -> tuple[int, str]:
    project, _, element_id = key.partition("#")
    return int(project), element_id
