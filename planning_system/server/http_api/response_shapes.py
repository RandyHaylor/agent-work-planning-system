"""response_shapes: the JSON a route returns where the command's domain result alone is not the shape
the api_client expects (build log #40). Protocol only: field naming and wrapping, no domain calls."""
from __future__ import annotations

from typing import Any

from planning_system.server.domain.references import Citation, provenance_line, user_message_lines
from planning_system.server.domain.references.citation_syntax import format_citation

from .json_encoding import to_json


def ended(_: Any) -> dict:
    return {"ended": True}


def revoked(credential_id: str):
    return lambda _: {"id": credential_id, "revoked": True}


def rotated(issued) -> dict:
    return {"id": issued.credential_id, **to_json(issued)}


def node_content(node_id: int, text: str):
    return lambda content: {"node_id": node_id, "text": text, **to_json(content)}


def assembled_context(context) -> dict:
    return {**to_json(context), "context": context.text}


def citation(cited) -> dict:
    return {**to_json(cited), "citation": format_citation(cited)}


def user_exchange(pre_text: str, user_message: str):
    """{reference_id, citation, ...}: `citation` covers exactly the user's lines (build log #78), ready to paste."""
    def shape(reference) -> dict:
        start, end = user_message_lines(pre_text, user_message)
        return {**reference_id(reference),
                "citation": format_citation(Citation(reference.id, start, end))}
    return shape


def captured_evidence(reference) -> dict:
    """{reference_id, citation of every line, provenance, ...} (build log #150): cite the lines that back the claim."""
    return {**reference_id(reference), "provenance": provenance_line(reference),
            "citation": format_citation(Citation(reference.id, 1, max(1, len(reference.text.splitlines()))))}


def rendered(citation_text: str):
    return lambda text: {"citation": citation_text, "text": text}


def reference_id(reference) -> dict:
    return {"reference_id": reference.id, **to_json(reference)}
