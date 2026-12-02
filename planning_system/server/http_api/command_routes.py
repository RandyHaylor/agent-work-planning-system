"""command_routes: the core routes (commands.catalog.CORE_ROUTES). Each handler only reads the request,
builds a command, runs it through the CommandRunner and returns JSON. No domain call, no SQL."""
from __future__ import annotations

from typing import Any, Callable, Optional, Union

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from planning_system.contract import Principal
from planning_system.server import commands as C
from planning_system.server.domain.content_review import ReviewedWith
from planning_system.prompt_builder.guidance_interface import GuidanceService
from planning_system.server.http_api.dependencies import command_runner, current_principal, guidance_service
from planning_system.server.http_api import response_shapes as shapes
from planning_system.server.http_api.json_encoding import to_json

router = APIRouter(tags=["core"])

Who = Depends(current_principal)
Runner = Depends(command_runner)


# ---- request bodies (protocol only)

class PasswordBody(BaseModel):
    password: str


class MintBody(BaseModel):
    role: str
    project_id: Optional[int] = None
    scope_node_id: Optional[int] = None
    agent_id: Optional[str] = None


class QuoteKeyBody(BaseModel):
    install_label: str


class AgentBody(BaseModel):
    agent_id: str
    host: Optional[str] = None
    platform: Optional[str] = None
    model: Optional[str] = None
    path: Optional[str] = None
    system: Optional[str] = None
    url: Optional[str] = None


class ProjectBody(BaseModel):
    title: str
    context_summary: str


class NodeBody(BaseModel):
    parent_id: int
    title: str
    level_label: str
    context_summary: str
    labels: list[str] = Field(default_factory=list)
    depends_on: Optional[list[int]] = None
    position: Optional[int] = None
    goal_statement: str = ""                  # the node's GSN Goal: the full claim (build log #124)


class NodePatch(BaseModel):
    title: Optional[str] = None
    goal_statement: Optional[str] = None
    level_label: Optional[str] = None
    context_summary: Optional[str] = None
    labels: Optional[list[str]] = None
    depends_on: Optional[list[int]] = None
    branch: Optional[str] = None
    preset: Optional[str] = None              # the worker's rules preset; "" = back to the default (#171)


class MoveBody(BaseModel):
    new_parent_id: Optional[int]
    position: int


class StateBody(BaseModel):
    state: str


class AssignBody(BaseModel):
    agent_id: str
    branch: Optional[str] = None              # None -> task/<node id>-<slug of title> (build log #91)


class SupplementaryBody(BaseModel):
    kind: str
    title: str
    context_summary: str
    goal_statement: str = ""
    challenges: Optional[str] = None          # the element an escalation disputes (a GSN Challenge)


class ContentBody(BaseModel):
    text: str
    tags: list[str] = Field(default_factory=list)
    type: Optional[str] = None                # GSN element type (planner / admin); none = a worker's proposal
    references: Optional[list[Union[dict, str]]] = None   # quotes: the inline reference JSON or [id:a-b]
    under: Optional[str] = None               # the element of the same node it hangs under


class ReplaceContentBody(BaseModel):
    text: str
    tags: Optional[list[str]] = None          # None keeps the old item's tags
    type: Optional[str] = None                # None keeps the element's type
    references: Optional[list[Union[dict, str]]] = None   # None keeps the element's references
    under: Optional[str] = None               # None keeps where it hangs


class LinkBody(BaseModel):
    relationship: str                         # SupportedBy | InContextOf | Challenges
    source: str
    target: str


def _tuple(items):
    return None if items is None else tuple(items)


class TakeReviewBody(BaseModel):
    project_id: int


class ReviewedWithBody(BaseModel):
    backend: Optional[str] = None
    model: Optional[str] = None
    profile: Optional[str] = None
    granularity: Optional[str] = None
    prompt_version: Optional[str] = None


class VerdictBody(BaseModel):
    passed: bool
    reason: str
    suggested_title: Optional[str] = None
    findings: list[str] = Field(default_factory=list)   # quote checks: the earlier quotes the new one changes
    reviewed_with: Optional[ReviewedWithBody] = None     # which reviewer produced it (build log #70)


class OverrideBody(BaseModel):
    note: str                                            # why the admin overrides the failed review (build log #142)


def _run(runner, command, principal: Optional[Principal], shape: Callable[[Any], Any] = to_json) -> Any:
    return to_json(shape(runner.run(command, principal)))


# ---- auth / identity

@router.post("/admin/sessions")
def start_admin_session(body: PasswordBody, runner=Runner):
    return _run(runner, C.StartAdminSession(body.password), None)


@router.delete("/admin/sessions")
def end_admin_session(principal: Principal = Who, runner=Runner):
    return _run(runner, C.EndAdminSession(), principal, shapes.ended)


class HaltBody(BaseModel):
    project_id: Optional[int] = None          # None = the whole system
    reason: str = ""


class UnhaltBody(BaseModel):
    project_id: Optional[int] = None


@router.post("/admin/halt")
def halt_system(body: HaltBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.HaltSystem(body.project_id, body.reason), principal)


@router.post("/admin/unhalt")
def unhalt_system(body: UnhaltBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.UnhaltSystem(body.project_id), principal)


@router.get("/admin/halt")
def get_halt_state(principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetHaltState(), principal)


@router.get("/me")
def me(principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetCurrentPrincipal(), principal)


@router.post("/credentials")
def mint_credential(body: MintBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.MintCredential(body.role, body.project_id, body.scope_node_id, body.agent_id),
                principal)


@router.post("/credentials/quote-key")
def mint_quote_key(body: QuoteKeyBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.MintQuoteKey(body.install_label), principal)


@router.post("/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.RevokeCredential(credential_id), principal, shapes.revoked(credential_id))


@router.post("/credentials/{credential_id}/rotate")
def rotate_credential(credential_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.RotateCredential(credential_id), principal, shapes.rotated)


@router.post("/agents")
def register_agent(body: AgentBody, principal: Principal = Who, runner=Runner):
    metadata = body.model_dump(exclude={"agent_id"}, exclude_none=True)
    return _run(runner, C.RegisterAgent(body.agent_id, metadata), principal)


# ---- tree

@router.post("/projects")
def create_project(body: ProjectBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.CreateProject(body.title, body.context_summary), principal)


@router.post("/nodes")
def create_node(body: NodeBody, principal: Principal = Who, runner=Runner):
    depends_on = None if body.depends_on is None else tuple(body.depends_on)
    return _run(runner, C.CreateNode(body.parent_id, body.title, body.level_label, body.context_summary,
                                     tuple(body.labels), depends_on, body.position, body.goal_statement), principal)


@router.get("/nodes")
def list_nodes_by_state(project_id: int, state: Optional[str] = None, principal: Principal = Who,
                        runner=Runner):
    return _run(runner, C.ListNodesByState(project_id, state), principal)


@router.get("/nodes/{node_id}")
def get_node(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetNode(node_id), principal)


@router.get("/nodes/{node_id}/children")
def list_children(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListChildren(node_id), principal)


@router.get("/nodes/{node_id}/ancestors")
def list_ancestors(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListAncestors(node_id), principal)


@router.get("/nodes/{node_id}/ready-children")
def list_ready_children(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListReadyChildren(node_id), principal)


@router.patch("/nodes/{node_id}")
def update_node(node_id: int, body: NodePatch, principal: Principal = Who, runner=Runner,
                guidance: GuidanceService = Depends(guidance_service)):
    fields = body.model_dump(exclude_unset=True)
    known = tuple(guidance.preset_names()) if "preset" in fields else ()
    return _run(runner, C.UpdateNode(node_id, fields, known), principal)


@router.post("/nodes/{node_id}/move")
def move_node(node_id: int, body: MoveBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.MoveNode(node_id, body.new_parent_id, body.position), principal)


@router.post("/nodes/{node_id}/state")
def set_node_state(node_id: int, body: StateBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SetNodeState(node_id, body.state), principal)


@router.post("/nodes/{node_id}/assign")
def assign_task(node_id: int, body: AssignBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.AssignTask(node_id, body.agent_id, body.branch), principal)


@router.post("/nodes/{node_id}/supplementary")
def create_supplementary_task(node_id: int, body: SupplementaryBody, principal: Principal = Who,
                              runner=Runner):
    return _run(runner, C.CreateSupplementaryTask(node_id, body.kind, body.title, body.context_summary,
                                                  body.goal_statement, body.challenges), principal)


@router.post("/nodes/{node_id}/content")
def add_node_content(node_id: int, body: ContentBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.AddNodeContent(node_id, body.text, tuple(body.tags), body.type, _tuple(body.references),
                                         body.under), principal, shapes.node_content(node_id, body.text))


@router.put("/nodes/{node_id}/content/{item}")
def replace_node_content(node_id: int, item: str, body: ReplaceContentBody,
                         principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReplaceNodeContent(node_id, item, body.text, _tuple(body.tags), body.type,
                                             _tuple(body.references), body.under), principal,
                shapes.node_content(node_id, body.text))


class ContentStatusBody(BaseModel):
    status: str                               # resolved | withdrawn
    note: str                                 # why; stored as the caller's own content item
    tags: list[str] = Field(default_factory=list)
    type: Optional[str] = None                # the note's GSN type (planner / admin)
    references: Optional[list[Union[dict, str]]] = None


@router.post("/nodes/{node_id}/content/{item}/status")
def set_content_status(node_id: int, item: str, body: ContentStatusBody, principal: Principal = Who,
                       runner=Runner):
    return _run(runner, C.SetContentStatus(node_id, item, body.status, body.note, tuple(body.tags),
                                           body.type, _tuple(body.references)), principal)


@router.post("/nodes/{node_id}/gap-check")
def check_task_gaps(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.CheckTaskGaps(node_id), principal)


@router.post("/nodes/{node_id}/submit")
def submit_node(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SubmitNode(node_id), principal)


@router.get("/nodes/{node_id}/content")
def list_node_content(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListNodeContent(node_id), principal)


@router.get("/nodes/{node_id}/context")
def assemble_node_context(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.AssembleNodeContext(node_id), principal, shapes.assembled_context)


@router.get("/nodes/{node_id}/brief")
def get_session_brief(node_id: int, role: str = "worker", principal: Principal = Who, runner=Runner,
                      guidance: GuidanceService = Depends(guidance_service)):
    """The short start prompt of a session (build log #72); the planning levels come from the guidance files."""
    return _run(runner, C.GetSessionBrief(node_id, role, tuple(guidance.planning_levels())), principal)


# ---- the project's GSN argument (build log #124)

@router.get("/projects/{project_id}/argument")
def get_project_argument(project_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetProjectArgument(project_id), principal)


@router.post("/projects/{project_id}/argument/links")
def link_argument(project_id: int, body: LinkBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.LinkArgument(project_id, body.relationship, body.source, body.target), principal)


@router.post("/projects/{project_id}/argument/links/remove")
def unlink_argument(project_id: int, body: LinkBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.UnlinkArgument(project_id, body.relationship, body.source, body.target), principal)


# ---- content review

@router.get("/reviews")
def list_reviews(project_id: int, status: Optional[str] = None, node_id: Optional[int] = None,
                 principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListReviews(project_id, status, node_id), principal)


@router.post("/reviews/take")
def take_review(body: TakeReviewBody, principal: Principal = Who, runner=Runner):
    packet = runner.run(C.TakeReview(body.project_id), principal)
    if packet is None:
        return Response(status_code=204)          # nothing pending
    return to_json(packet)


@router.get("/reviews/{review_id}")
def get_review(review_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetReview(review_id), principal)


@router.post("/reviews/{review_id}/verdict")
def submit_review_verdict(review_id: str, body: VerdictBody, principal: Principal = Who, runner=Runner):
    reviewed_with = None if body.reviewed_with is None else ReviewedWith(**body.reviewed_with.model_dump())
    return _run(runner, C.SubmitReviewVerdict(review_id, body.passed, body.reason, body.suggested_title,
                                              tuple(body.findings), reviewed_with), principal)


@router.post("/reviews/{review_id}/release")
def release_review(review_id: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ReleaseReview(review_id), principal)


@router.post("/reviews/{review_id}/override")
def override_review(review_id: str, body: OverrideBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.OverrideReview(review_id, body.note), principal)


# ---- knowledge bases (roadmap step 12)

class KnowledgeBaseBody(BaseModel):
    title: str
    summary: str


class ExposureBody(BaseModel):
    project_id: int
    exposed: bool = True


class WorkerDefaultBody(BaseModel):
    project_id: int
    on: bool = True


class WhitelistBody(BaseModel):
    kb_ids: list[int] = []


class PageBody(BaseModel):
    title: str
    summary: str                              # one line, shown in the table of contents
    text: str
    parent_id: Optional[int] = None
    page_id: Optional[int] = None             # a new version of this page


class ProposalBody(BaseModel):
    node_id: int                              # the proposer's own node
    title: str
    summary: str
    text: str
    page_id: Optional[int] = None             # the page it would replace


class MergeBody(BaseModel):
    parent_id: Optional[int] = None
    page_id: Optional[int] = None
    title: Optional[str] = None
    summary: Optional[str] = None


class RejectBody(BaseModel):
    note: str


@router.post("/knowledge-bases")
def create_knowledge_base(body: KnowledgeBaseBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.CreateKnowledgeBase(body.title, body.summary), principal)


@router.get("/knowledge-bases")
def list_knowledge_bases(principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListKnowledgeBases(), principal)


@router.post("/knowledge-bases/{kb_id}/exposure")
def set_knowledge_base_exposure(kb_id: int, body: ExposureBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SetKnowledgeBaseExposure(kb_id, body.project_id, body.exposed), principal)


@router.post("/knowledge-bases/{kb_id}/worker-default")
def set_knowledge_base_worker_default(kb_id: int, body: WorkerDefaultBody, principal: Principal = Who,
                                      runner=Runner):
    return _run(runner, C.SetKnowledgeBaseWorkerDefault(kb_id, body.project_id, body.on), principal)


@router.put("/nodes/{node_id}/kb-whitelist")
def set_node_knowledge_base_whitelist(node_id: int, body: WhitelistBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SetNodeKnowledgeBaseWhitelist(node_id, tuple(body.kb_ids)), principal)


@router.get("/nodes/{node_id}/kb-whitelist")
def get_node_knowledge_base_whitelist(node_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetNodeKnowledgeBaseWhitelist(node_id), principal)


@router.get("/knowledge-bases/{kb_id}/toc")
def get_knowledge_base_toc(kb_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetKnowledgeBaseToc(kb_id), principal)


@router.get("/knowledge-bases/{kb_id}/pages/{page_id}")
def get_knowledge_base_page(kb_id: int, page_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.GetKnowledgeBasePage(kb_id, page_id), principal)


@router.post("/knowledge-bases/{kb_id}/pages")
def write_knowledge_base_page(kb_id: int, body: PageBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.WriteKnowledgeBasePage(kb_id, body.title, body.summary, body.text, body.parent_id,
                                                 body.page_id), principal)


@router.get("/knowledge-bases/{kb_id}/search")
def search_knowledge_base(kb_id: int, terms: str, principal: Principal = Who, runner=Runner):
    return _run(runner, C.SearchKnowledgeBase(kb_id, terms), principal)


@router.post("/knowledge-bases/{kb_id}/proposals")
def propose_knowledge_base_entry(kb_id: int, body: ProposalBody, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ProposeKnowledgeBaseEntry(kb_id, body.node_id, body.title, body.summary, body.text,
                                                    body.page_id), principal)


@router.get("/projects/{project_id}/kb-proposals")
def list_knowledge_base_proposals(project_id: int, principal: Principal = Who, runner=Runner):
    return _run(runner, C.ListKnowledgeBaseProposals(project_id), principal)


@router.post("/nodes/{node_id}/content/{item}/kb-merge")
def merge_knowledge_base_proposal(node_id: int, item: str, body: MergeBody, principal: Principal = Who,
                                  runner=Runner):
    return _run(runner, C.MergeKnowledgeBaseProposal(node_id, item, body.parent_id, body.page_id, body.title,
                                                     body.summary), principal)


@router.post("/nodes/{node_id}/content/{item}/kb-reject")
def reject_knowledge_base_proposal(node_id: int, item: str, body: RejectBody, principal: Principal = Who,
                                   runner=Runner):
    return _run(runner, C.RejectKnowledgeBaseProposal(node_id, item, body.note), principal)

