"""document: a case as one schema-validated JSON document."""
from .document_codec import (SCHEMA_PATH, case_from_document, case_to_document, reference_from_dict,
                             reference_to_dict, validate_document)

__all__ = ["SCHEMA_PATH", "case_from_document", "case_to_document", "reference_from_dict", "reference_to_dict",
           "validate_document"]
