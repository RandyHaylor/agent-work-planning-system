"""assurance_case: a standalone assurance-case tool modelled on Goal Structuring Notation (GSN Community Standard
Version 3, SCSC Assurance Case Working Group [GSN_SWG], CC BY 4.0, https://scsc.uk/gsn).

It holds cases: typed GSN elements with identifiers and statements, SupportedBy / InContextOf relationships,
undeveloped marking, and the dialectic Challenges relationship and Defeated decorator. Structure only: it never
resolves a Solution's reference and never judges whether a claim is true. Verification belongs to whoever uses it.
It imports nothing from the system that uses it."""
from .document import SCHEMA_PATH, case_from_document, case_to_document
from .editing import CaseEditor
from .errors import CaseError, CaseNotFound, IllFormedCase, UnknownElement
from .model import AssuranceCase, Element, ElementType, Relationship, RelationshipType
from .service import AssuranceCases
from .store import CaseStore, InMemoryCaseStore

__all__ = ["AssuranceCase", "AssuranceCases", "CaseEditor", "CaseError", "CaseNotFound", "CaseStore", "Element",
           "ElementType", "IllFormedCase", "InMemoryCaseStore", "Relationship", "RelationshipType", "SCHEMA_PATH",
           "UnknownElement", "case_from_document", "case_to_document"]
