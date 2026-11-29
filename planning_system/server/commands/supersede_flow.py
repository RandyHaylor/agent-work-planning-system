"""supersede_flow: newer evidence supersedes the old; nothing is replaced. Shared by the commands that trigger it
(like content_submission for content writes). Model checks run on review-mode clients, never here.

- User quotes: every user quote cited for the first time in a project gets the all-quotes check (one review listing
  every earlier cited user quote). Each earlier quote the reviewer finds it contradicts or replaces is superseded by
  the new one at once, before any review. The old quote stays as history; reads follow
  it to the newer one.
- Documents: the planner marks a newer copy as superseding (SupersedeReference), applied at once.
- Then every claim-reviewed item (written by a planner or admin, #95) citing the old reference gets a supersede
  review against the newer one; a mismatch is fixed like any failed review, and gates new nodes until it passes.

User 2026-11-28: "you don't do that checks before the superseding item is applied, and you supersede you don't
replace. Once a superseding user or document reference is added then things get reviewed. The incoming citation is
not contingent on the reviews"; "Every new cited user quote means seeing all user quotes and the new one to see if
there's a match.\""""
from __future__ import annotations

import logging

from planning_system.errors import Invalid, NotFound
from planning_system.server.domain.content_review import TARGET_CONTENT, TARGET_QUOTE_CHECK, ReviewRecord
from planning_system.server.domain.project_tree import CLOSED_CONTENT_STATUSES
from planning_system.server.domain.references import (ORIGIN_DOCUMENT, ORIGIN_KNOWLEDGE_BASE,
                                                      ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE)

USER_ORIGINS = (ORIGIN_USER_EXCHANGE, ORIGIN_PROPOSAL_RESPONSE)
DOCUMENT_ORIGINS = (ORIGIN_DOCUMENT, ORIGIN_KNOWLEDGE_BASE)

log = logging.getLogger(__name__)


def project_citations(services, project_id: int) -> list:
    """Every citation in the project: its nodes' content items and its nodes' assurance-case elements."""
    found = list(services.tree.project_citations(project_id))
    if services.case_verification is not None:
        found += services.case_verification.project_citations(project_id)
    return found


def _project_user_quotes(services, project_id: int) -> set[str]:
    return {c.citation.reference_id for c in project_citations(services, project_id)
            if services.references.get(c.citation.reference_id, follow_superseded=False).origin in USER_ORIGINS}


# ---- the all-quotes check (row K)

def open_quote_checks(services, project_id: int, node_id: int, item_id: str, citations) -> list[ReviewRecord]:
    """A user quote cited for the first time in the project is checked against every user quote cited there."""
    cited = project_citations(services, project_id)
    opened = []
    for reference_id in dict.fromkeys(c.reference_id for c in citations):
        if services.references.get(reference_id, follow_superseded=False).origin not in USER_ORIGINS:
            continue
        elsewhere = [c for c in cited if c.citation.reference_id == reference_id and c.content_reference_id != item_id]
        others = [c for c in cited if c.citation.reference_id != reference_id and services.references.get(
            c.citation.reference_id, follow_superseded=False).origin in USER_ORIGINS]
        if not elsewhere and others:
            opened.append(services.reviews.open_quote_check(project_id, node_id, item_id, reference_id))
    return opened


def after_verdict(services, record: ReviewRecord) -> None:
    """A quote check's findings: each earlier user quote of the project the new one contradicts or replaces is
    superseded by it at once. A finding that names no such quote (unknown, the new quote itself, a document,
    already superseded) is ignored and logged."""
    if record.target_kind != TARGET_QUOTE_CHECK:
        return
    new_id = record.against_reference_id
    earlier = _project_user_quotes(services, record.project_id) - {new_id}
    for old_id in dict.fromkeys(record.findings):
        old = _reference_or_none(services, old_id)
        if old_id not in earlier or old is None or old.superseded_by:
            log.warning("quote check %s: ignoring finding %r (not a current earlier user quote of project %s)",
                        record.id, old_id, record.project_id)
            continue
        supersede(services, record.project_id, old_id, new_id)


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
    """Supersede (never replace) old by new, then a supersede review of every claim-reviewed item citing old."""
    services.references.supersede(old_id, new_id)
    reviewed_items = {r.content_reference_id for r in services.reviews.list(project_id)
                      if r.target_kind == TARGET_CONTENT}
    opened, seen = [], set()
    for cited in project_citations(services, project_id):
        key = (cited.node_id, cited.content_reference_id)
        if cited.citation.reference_id != old_id or key in seen:
            continue
        seen.add(key)
        if cited.content_reference_id not in reviewed_items or _closed(services, *key):
            continue                        # a worker's turn-in (not claim-reviewed, #95) or a closed item
        opened.append(services.reviews.open_supersede(project_id, cited.node_id, cited.content_reference_id,
                                                      old_id, new_id))
    if services.case_verification is not None:
        opened.extend(services.case_verification.reverify_citing(project_id, old_id))
    return opened


def _closed(services, node_id: int, item_id: str) -> bool:
    item = next((c for c in services.tree.content(node_id) if c.reference_id == item_id), None)
    return item is not None and item.status in CLOSED_CONTENT_STATUSES
