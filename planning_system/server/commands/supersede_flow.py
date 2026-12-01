"""supersede_flow: newer evidence supersedes the old; nothing is replaced. Shared by the commands that trigger it
(like content_submission for content writes). Model checks run on review-mode clients, never here.

- User quotes: every user quote cited for the first time in a project gets the all-quotes check (one review listing
  every other cited user quote). For each quote the reviewer finds it contradicts or replaces, the one the user said
  earlier is superseded by the one said later (each quote's `captured_at`), at once, before any review. The old quote stays as history; reads follow
  it to the newer one.
- Documents: the planner marks a newer copy as superseding (SupersedeReference), applied at once.
- Then every submitted GSN element with the old reference in its evidence scope gets a supersede review against the
  newer one; a mismatch is fixed like any failed review, and gates new nodes until it passes.

User 2026-11-28: "you don't do that checks before the superseding item is applied, and you supersede you don't
replace. Once a superseding user or document reference is added then things get reviewed. The incoming citation is
not contingent on the reviews"; "Every new cited user quote means seeing all user quotes and the new one to see if
there's a match.\""""
from __future__ import annotations

import logging

from planning_system.errors import Invalid, NotFound
from planning_system.server.domain.content_review import TARGET_QUOTE_CHECK, ReviewRecord
from planning_system.server.domain.references import (ORIGIN_DOCUMENT, ORIGIN_KNOWLEDGE_BASE,
                                                      ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE)

USER_ORIGINS = (ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE)
DOCUMENT_ORIGINS = (ORIGIN_DOCUMENT, ORIGIN_KNOWLEDGE_BASE)

log = logging.getLogger(__name__)


def project_citations(services, project_id: int) -> list:
    """Every citation in the project: its workers' proposals (inline) and its GSN elements' references."""
    return list(services.tree.project_citations(project_id)) + services.case_verification.project_citations(
        project_id)


def _project_user_quotes(services, project_id: int) -> set[str]:
    return {c.citation.reference_id for c in project_citations(services, project_id)
            if services.references.get(c.citation.reference_id, follow_superseded=False).origin in USER_ORIGINS}


# ---- the all-quotes check (row K)

def open_quote_checks(services, project_id: int, node_id: int, item_id: str, citations) -> list[ReviewRecord]:
    """A user quote cited for the first time in the project is checked against every user quote cited there."""
    cited = project_citations(services, project_id)
    checked = {r.against_reference_id for r in services.reviews.for_item(item_id) if r.target_kind == TARGET_QUOTE_CHECK}
    opened = []
    for reference_id in dict.fromkeys(c.reference_id for c in citations):
        if reference_id in checked:          # already checked for this item (an element submitted again)
            continue
        if services.references.get(reference_id, follow_superseded=False).origin not in USER_ORIGINS:
            continue
        elsewhere = [c for c in cited if c.citation.reference_id == reference_id and c.content_reference_id != item_id]
        others = [c for c in cited if c.citation.reference_id != reference_id and services.references.get(
            c.citation.reference_id, follow_superseded=False).origin in USER_ORIGINS]
        if not elsewhere and others:
            opened.append(services.reviews.open_quote_check(project_id, node_id, item_id, reference_id))
    return opened


def after_verdict(services, record: ReviewRecord) -> None:
    """A quote check's findings: for each other user quote of the project the newly cited one contradicts or
    replaces, the one the user said earlier is superseded at once by the one said later, whichever was cited first
    (build log #100: a newer statement of the user supersedes an older one; #168). A finding that names no such
    quote (unknown, the new quote itself, a document, already superseded) is ignored and logged."""
    if record.target_kind != TARGET_QUOTE_CHECK:
        return
    cited_id = record.against_reference_id
    others = _project_user_quotes(services, record.project_id) - {cited_id}
    for other_id in dict.fromkeys(record.findings):
        other = _reference_or_none(services, other_id)
        if other_id not in others or other is None or other.superseded_by:
            log.warning("quote check %s: ignoring finding %r (not a current other user quote of project %s)",
                        record.id, other_id, record.project_id)
            continue
        cited = services.references.get(cited_id, follow_superseded=False)
        older, newer = (cited, other) if cited.said_at() < other.said_at() else (other, cited)
        if older.superseded_by:             # the cited quote was said earlier and an earlier finding superseded it
            log.warning("quote check %s: %s is already superseded by %s; not also by %s", record.id, older.id,
                        older.superseded_by, newer.id)
            continue
        supersede(services, record.project_id, older.id, newer.id)


def _reference_or_none(services, reference_id):
    try:
        return services.references.get(reference_id, follow_superseded=False)
    except NotFound:                        # the reviewer named an id that doesn't exist
        return None


# ---- documents: the planner marks a newer copy

def check_document_pair(services, project_id: int, old_id: str, new_id: str) -> None:
    """Invalid unless both are documents, different, the old one current and cited in the project."""
    if old_id == new_id:
        raise Invalid("a reference can't supersede itself")
    old = services.references.get(old_id, follow_superseded=False)
    new = services.references.get(new_id, follow_superseded=False)
    if old.origin not in DOCUMENT_ORIGINS or new.origin not in DOCUMENT_ORIGINS:
        raise Invalid(f"only a document can be marked as superseded by a newer copy (got {old.origin} -> "
                      f"{new.origin}); a user quote is superseded by the all-quotes check when the newer one is cited")
    if old.superseded_by:
        raise Invalid(f"{old_id} is already superseded by {old.superseded_by}")
    if not any(c.citation.reference_id == old_id for c in project_citations(services, project_id)):
        raise Invalid(f"{old_id} is not cited in project {project_id}")


# ---- both

def supersede(services, project_id: int, old_id: str, new_id: str) -> list[ReviewRecord]:
    """Supersede (never replace) old by new, then a supersede review of every submitted element with old in its
    evidence scope (a worker's proposal is not claim-reviewed: the planner evaluates it)."""
    services.references.supersede(old_id, new_id)
    return services.case_verification.reverify_citing(project_id, old_id, new_id)
