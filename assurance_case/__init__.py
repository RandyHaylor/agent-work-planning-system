"""assurance_case: a standalone assurance-case tool modelled on Goal Structuring Notation (GSN Community Standard
Version 3, SCSC Assurance Case Working Group [GSN_SWG], CC BY 4.0, https://scsc.uk/gsn).

It holds cases: typed GSN elements with identifiers, statements and references, SupportedBy / InContextOf
relationships, undeveloped marking, and the dialectic Challenges relationship and Defeated decorator. Every element
can carry references, stored inline in the case document in one JSON form (a W3C Web Annotation SpecificResource:
source IRI plus optional selector). The core never reads what a reference points at: a host injects a
ReferenceProvider for that, and without one references read as their raw locators. It never judges whether a claim
is true; verification belongs to whoever uses it. It imports nothing from the system that uses it."""
from .document import SCHEMA_PATH, case_from_document, case_to_document, reference_from_dict, reference_to_dict
from .editing import CaseEditor
from .errors import CaseError, CaseNotFound, IllFormedCase, UnknownElement
from .model import AssuranceCase, Element, ElementType, Reference, Relationship, RelationshipType, Selector
from .references import LocatorOnly, ReferenceProvider, ResolvedReference
from .service import AssuranceCases
from .store import CaseStore, InMemoryCaseStore

__all__ = ["AssuranceCase", "AssuranceCases", "CaseEditor", "CaseError", "CaseNotFound", "CaseStore", "Element",
           "ElementType", "IllFormedCase", "InMemoryCaseStore", "LocatorOnly", "Reference", "ReferenceProvider",
           "Relationship", "RelationshipType", "ResolvedReference", "SCHEMA_PATH", "Selector", "UnknownElement",
           "case_from_document", "case_to_document", "reference_from_dict", "reference_to_dict"]
