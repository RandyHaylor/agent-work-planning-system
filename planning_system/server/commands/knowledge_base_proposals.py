"""Knowledge base proposals (roadmap step 12; the restored hand-off rule: durable information becomes a kb proposal).
A proposal is an ordinary content item on the worker's own node (one generic node type), tagged `kb_proposal` and
`kb:<id>` (and `kb_page:<id>` to replace a page), its text "KB proposal: <title>" / "Summary: <summary>" / blank /
body. The project's planner (or the admin) lists them, merges one into the knowledge base (the page is written, the
proposal closed `resolved`) or rejects it (closed `withdrawn`). The closing note is stored as node text, not as a GSN
element: a proposal is not part of the argument."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Optional

from planning_system.contract import Forbidden, Invalid, NotFound, Principal
from planning_system.server.domain.project_tree import CONTENT_OPEN, find_item

from .command import ReadCommand, WriteCommand
from .content_submission import add_item, writes_elements
from .permissions import CanAddContent, CanEditArgument, CanEditNode, Permission
from .request_authorizer import knowledge_base_facts

PROPOSAL_TAG = "kb_proposal"
TITLE_PREFIX, SUMMARY_PREFIX = "KB proposal: ", "Summary: "
PROPOSAL_MESSAGE = ("stored as a knowledge base proposal; the planner (or admin) reviews it and merges it into the "
                    "knowledge base (`planning kb proposals`, then `planning kb merge` or `planning kb reject`)")


@dataclass(frozen=True)
class KnowledgeBaseProposal:
    node_id: int
    item: str
    kb_id: int
    page_id: Optional[int]           # the page it replaces; None = a new page
    title: str
    summary: str
    body: str
    author: str


def proposal_text(title: str, summary: str, body: str) -> str:
    return f"{TITLE_PREFIX}{title.strip()}\n{SUMMARY_PREFIX}{summary.strip()}\n\n{body.strip()}"


def read_proposal(node_id: int, content) -> Optional[KnowledgeBaseProposal]:
    """The proposal in an open content item, or None when the item is not one."""
    tags = set(content.tags)
    if PROPOSAL_TAG not in tags or content.status != CONTENT_OPEN:
        return None
    kb_id = _tag_number(tags, "kb:")
    if kb_id is None:
        return None
    return KnowledgeBaseProposal(node_id, content.item, kb_id, _tag_number(tags, "kb_page:"),
                                 *_parts(content.text), content.author)


def _tag_number(tags, prefix: str) -> Optional[int]:
    for tag in tags:
        if tag.startswith(prefix) and tag[len(prefix):].isdigit():
            return int(tag[len(prefix):])
    return None


def _parts(text: str) -> tuple[str, str, str]:
    head, _, body = text.partition("\n\n")
    lines = head.splitlines()
    title = lines[0][len(TITLE_PREFIX):] if lines and lines[0].startswith(TITLE_PREFIX) else (lines or [""])[0]
    summary = next((line[len(SUMMARY_PREFIX):] for line in lines[1:] if line.startswith(SUMMARY_PREFIX)), "")
    return title.strip(), summary.strip(), body.strip()


@dataclass(frozen=True)
class ProposeKnowledgeBaseEntry(WriteCommand):
    """A worker proposes durable information for a KB exposed to its project, on its own node."""
    kb_id: int
    node_id: int
    title: str
    summary: str
    text: str
    page_id: Optional[int] = None

    def required_permission(self) -> Permission:
        return CanAddContent(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        if writes_elements(principal):
            raise Invalid("planners and the admin write knowledge base pages themselves: planning kb write "
                          "(or merge a worker's proposal: planning kb merge)")
        if not services.policy.can_read_knowledge_base(principal, knowledge_base_facts(services, self.kb_id, principal)):
            raise Forbidden(f"knowledge base {self.kb_id} is not shown to your task (`planning kb list` lists the ones you see)")
        if not self.title.strip() or not self.summary.strip() or "\n" in self.summary.strip():
            raise Invalid("a proposal needs a title and a one-line summary (--title, --summary)")
        if self.page_id is not None:
            services.knowledge_bases.page(self.kb_id, self.page_id)
        tags = (PROPOSAL_TAG, f"kb:{self.kb_id}") + ((f"kb_page:{self.page_id}",) if self.page_id else ())
        stored = add_item(services, self.node_id, principal, proposal_text(self.title, self.summary, self.text), tags)
        return dataclasses.replace(stored, message=PROPOSAL_MESSAGE)


@dataclass(frozen=True)
class ListKnowledgeBaseProposals(ReadCommand):
    """The open proposals on every node of the project: the planner's (or admin's) to merge or reject."""
    project_id: int

    def required_permission(self) -> Permission:
        return CanEditArgument(self.project_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        found = []
        for node in services.tree.list_nodes(self.project_id):
            for content in services.tree.content(node.id):
                proposal = read_proposal(node.id, _with_text(services, content))
                if proposal is not None:
                    found.append(proposal)
        return found


@dataclass(frozen=True)
class MergeKnowledgeBaseProposal(WriteCommand):
    """Writes the proposal as a page (new, or a new version of the page it names or --page) and closes it resolved.
    The title, summary and parent can be changed while merging."""
    node_id: int
    item: str
    parent_id: Optional[int] = None
    page_id: Optional[int] = None
    title: Optional[str] = None
    summary: Optional[str] = None

    def required_permission(self) -> Permission:
        return CanEditNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        proposal = _open_proposal(services, self.node_id, self.item)
        _require_write(services, principal, proposal.kb_id)
        page = services.knowledge_bases.write_page(proposal.kb_id, self.title or proposal.title,
                                                   self.summary or proposal.summary, proposal.body,
                                                   self.parent_id, self.page_id or proposal.page_id)
        _close(services, self.node_id, proposal.item, "resolved",
               f"Merged into knowledge base {proposal.kb_id} as page {page.id}.")
        return {"node_id": self.node_id, "item": proposal.item, "status": "resolved", "page": page}


@dataclass(frozen=True)
class RejectKnowledgeBaseProposal(WriteCommand):
    node_id: int
    item: str
    note: str

    def required_permission(self) -> Permission:
        return CanEditNode(self.node_id)

    def run(self, services, principal: Optional[Principal]) -> Any:
        if not self.note.strip():
            raise Invalid("a note saying why is required (--note \"...\")")
        proposal = _open_proposal(services, self.node_id, self.item)
        _require_write(services, principal, proposal.kb_id)
        _close(services, self.node_id, proposal.item, "withdrawn", f"Not merged: {self.note.strip()}")
        return {"node_id": self.node_id, "item": proposal.item, "status": "withdrawn"}


def _with_text(services, content):
    """A content item with its text read from the reference library."""
    return _Item(content.item, frozenset(content.tags), content.status, content.author,
                 services.references.get(content.reference_id, follow_superseded=False).text)


@dataclass(frozen=True)
class _Item:
    item: str
    tags: frozenset
    status: str
    author: str
    text: str


def _open_proposal(services, node_id: int, item: str) -> KnowledgeBaseProposal:
    content = find_item(services.tree.content(node_id), item)
    proposal = None if content is None else read_proposal(node_id, _with_text(services, content))
    if proposal is None:
        raise NotFound(f"no open knowledge base proposal {item!r} on node {node_id} (`planning kb proposals`)")
    return proposal


def _require_write(services, principal, kb_id: int) -> None:
    if not services.policy.can_write_knowledge_base(principal, knowledge_base_facts(services, kb_id, principal)):
        raise Forbidden(f"knowledge base {kb_id} is not exposed to your project; the admin can merge it")


def _close(services, node_id: int, item: str, status: str, note: str) -> None:
    reference = services.references.store_node_text(note, node_id)
    services.tree.set_content_status(node_id, item, status, reference.id)
