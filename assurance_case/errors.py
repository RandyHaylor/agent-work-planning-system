"""Errors of the assurance_case core. Its own types: the core knows nothing of the system that uses it."""


class CaseError(ValueError):
    """Base of every assurance_case error."""


class IllFormedCase(CaseError):
    """The edit would break a GSN structural rule or the document schema."""


class UnknownElement(CaseError):
    """An element identifier the case does not hold."""


class CaseNotFound(CaseError):
    """No case with that identifier."""
