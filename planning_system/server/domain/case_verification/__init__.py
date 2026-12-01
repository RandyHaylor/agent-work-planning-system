"""case_verification: the verification wrapper around the standalone assurance_case core (GSN, build log #106, #124).
The project's argument is the node tree (node_argument). Submitting a node puts each of its draft parts up for review
in the review ledger, where the reviewer judges it: is every sentence of its statement backed by the user or document
references in its evidence scope (its own and those of the Solutions directly under it; the Goals and Strategies
directly under it are claims it relies on, reviewed separately), and (for a content element) is it the right GSN type. Draft nodes and failed or
pending reviews gate new nodes. Public: CaseVerification (ABC), CaseVerificationService, ElementStatus, UNREVIEWED,
PartHistory, ReviewHistoryEntry, VerifiedArgument, verified_argument, element_key."""
from .case_verification import CaseVerificationService
from .element_fingerprint import element_key
from .evidence_switches import EvidenceCheckSwitches
from .interface import CaseVerification
from .types import UNREVIEWED, ElementStatus, PartHistory, ReviewHistoryEntry
from .wiring import VerifiedArgument, verified_argument

__all__ = ["CaseVerification", "CaseVerificationService", "ElementStatus", "EvidenceCheckSwitches", "PartHistory",
           "ReviewHistoryEntry",
           "UNREVIEWED", "VerifiedArgument",
           "element_key", "verified_argument"]
