"""Types for content_review: a review record about one target (a content item; never a node state or node
type). The packet a reviewer gets (quotes already resolved
and inlined, SoT's "no Read needed"), and the verdict."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from planning_system.server.domain.references import Citation

PENDING, TAKEN, PASSED, FAILED, SUPERSEDED = "pending", "taken", "passed", "failed", "superseded"
OVERRIDDEN = "overridden"            # a failed review the admin overrode, with a note (roadmap step 4, #142)
CHANGES_FOUND = "changes_found"      # a quote check that found earlier quotes the new one changes (#144)
SKIPPED = "skipped"                  # its evidence check is switched off in config (#144)
STATUSES = (PENDING, TAKEN, PASSED, FAILED, CHANGES_FOUND, OVERRIDDEN, SKIPPED, SUPERSEDED)
BLOCKING_STATUSES = frozenset({PENDING, TAKEN, FAILED})   # no new node in the project with these (log #99)
DEFAULT_LEASE = timedelta(minutes=10)

# what a record is about
TARGET_ELEMENT = "element"           # one GSN element of the argument (a node's Goal or a content element, #124)
TARGET_SUPERSEDE = "supersede"       # an element against the newer reference that superseded one in its evidence
TARGET_QUOTE_CHECK = "quote_check"   # a new user quote against every user quote cited in the project
TARGET_GAP_CHECK = "gap_check"       # a task node's worker brief: can the work be done from it alone? (step 12)
TARGET_KINDS = (TARGET_ELEMENT, TARGET_SUPERSEDE, TARGET_QUOTE_CHECK, TARGET_GAP_CHECK)
OVERRIDABLE_KINDS = frozenset({TARGET_ELEMENT, TARGET_SUPERSEDE, TARGET_GAP_CHECK})
# keep a new node from being added (#99, #100, #124)
GATING_KINDS = frozenset({TARGET_ELEMENT, TARGET_SUPERSEDE})


def decided_status(target_kind: str, passed: bool) -> str:
    """passed | failed; a quote check that did not pass found changes (build log #144)."""
    if passed:
        return PASSED
    return CHANGES_FOUND if target_kind == TARGET_QUOTE_CHECK else FAILED


@dataclass(frozen=True)
class ReviewedWith:
    """Which reviewer produced a verdict (build log #70); every field as the client reports it."""
    backend: Optional[str] = None            # local_llm | claude_code
    model: Optional[str] = None
    profile: Optional[str] = None            # reviewer profile name; None when set by flags only
    granularity: Optional[str] = None        # per_sentence | bulk | both
    prompt_version: Optional[str] = None     # hash of the client's review prompt texts

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["ReviewedWith"]:
        if not data:
            return None
        return cls(**{name: data.get(name) for name in cls.__dataclass_fields__})


@dataclass(frozen=True)
class ReviewRecord:
    id: str                          # "rev-<uuid4>"
    project_id: int
    node_id: int
    content_reference_id: str        # the element key "<project id>#<element id>" (quote_check: of the element
                                     # first citing the quote)
    status: str
    reviewer: Optional[str]          # agent id holding / having held it
    taken_at: Optional[datetime]
    reason: str                      # reviewer's reason (SoT: <= 15 words)
    suggested_title: Optional[str]   # SoT's amended_short_title; NOT auto-applied
    created_at: datetime
    decided_at: Optional[datetime]
    target_kind: str = TARGET_ELEMENT
    against_reference_id: Optional[str] = None   # supersede: the newer reference; quote_check: the new user quote
    replaces_reference_id: Optional[str] = None  # supersede: the older (now superseded) reference the item cites
    findings: tuple[str, ...] = ()               # quote_check: the earlier quotes (reference ids) it changes;
                                                 # gap_check: the gaps, one line each
    reviewed_with: Optional[ReviewedWith] = None  # the reviewer of the submitted verdict
    subject_version: Optional[str] = None        # element: fingerprint of what was put up for review
    judged_statement: str = ""                   # element / supersede: the statement as it was put up for review
    judged_references: tuple[str, ...] = ()      # element / supersede: its own references then (citations "[ref:a-b]")
    verdict: Optional[str] = None                # passed | failed once decided; kept when later superseded (#138)
    because: str = ""                            # element / supersede: why it was opened (#143)
    override_note: str = ""                      # the admin's note when it overrode this failed review (#142)
    overridden_at: Optional[datetime] = None


@dataclass(frozen=True)
class JudgedSubject:
    """What an element or supersede review judges, as written when it was opened (build log #138): kept on the record
    so a later rewording never changes what an old review is shown to have judged."""
    statement: str
    references: tuple[str, ...] = ()             # the element's own references (citations "[ref:a-b]")
    because: str = ""                            # why the review was opened, as the history shows it (#143)


@dataclass(frozen=True)
class ResolvedCitation:
    citation: Citation
    origin: str
    quoted_text: str                 # exact lines
    pre_text: str                    # user_exchange only: what came before the quoted lines
    full_text: str                   # user_exchange/proposal_response: whole entry; documents: ""
    provenance: str = ""             # one line: where the reference came from (build log #153)
    said_at: str = ""                # user quotes: when the user said it (ISO 8601); documents: ""


@dataclass(frozen=True)
class Comparison:
    """supersede packets (documents): one citation of the old reference and where its lines sit in the newer
    copy."""
    citation: Citation
    old_text: str
    new_text: str                    # "" when every cited line was deleted
    new_start: Optional[int]
    new_end: Optional[int]


@dataclass(frozen=True)
class ReviewPacket:
    review_id: str
    node_title: str
    node_context_summary: str
    claim_text: str                  # the element's statement; "" for quote_check packets
    citations: tuple[ResolvedCitation, ...]
    kind: str = TARGET_ELEMENT
    against_reference_id: Optional[str] = None          # supersede / quote_check: the newer reference
    against_text: str = ""                              # supersede, documents: the whole newer copy
    comparisons: tuple[Comparison, ...] = ()            # supersede, documents: old cited lines -> newer copy
    subject: Optional[ResolvedCitation] = None          # quote_check / supersede of a quote: the newer statement
    element_id: str = ""                                # the GSN element identifier
    element_type: str = ""                              # its GSN type
    structure: str = ""                                 # its GSN neighbours, one per line
    judge_type: bool = False                            # the writer chose the type: the reviewer judges it
    relies_on: tuple[str, ...] = ()                     # claims under it, reviewed separately (not quotes)
    check: str = "evidence"                             # evidence | argument, read from its structure (#141)
    context: tuple[str, ...] = ()                       # argument check: Context/Assumption/Justification of it


@dataclass(frozen=True)
class ReviewSubject:
    """What an element or supersede review is about, as the argument reads it: handed to the ledger by the
    verification wrapper (content_review knows nothing of GSN)."""
    node_title: str
    node_context_summary: str
    claim_text: str
    citations: tuple[Citation, ...]                     # the references in its evidence scope
    element_id: str = ""
    element_type: str = ""
    structure: str = ""
    judge_type: bool = False
    relies_on: tuple[str, ...] = ()
    check: str = "evidence"
    context: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verdict:                       # SoT PerOperationVerdict, one op per review
    passed: bool
    reason: str
    suggested_title: Optional[str] = None
    findings: tuple[str, ...] = ()   # quote_check: reference ids of the earlier quotes the new one changes
    reviewed_with: Optional[ReviewedWith] = None
