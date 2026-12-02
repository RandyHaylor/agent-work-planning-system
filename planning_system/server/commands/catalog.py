"""The route -> command table (05-spec-commands.md "Command list" + log #17 routes). The routers and
the tests both check against it. /guidance routes are not here: they read files through
prompt_builder's own guidance_service, not a command (log #25)."""
from __future__ import annotations

from .add_node_content import AddNodeContent
from .assemble_node_context import AssembleNodeContext
from .assign_task import AssignTask
from .check_task_gaps import CheckTaskGaps
from .argument_commands import GetProjectArgument, LinkArgument, SubmitNode, UnlinkArgument
from .cite_cache_item import CiteCacheItem
from .create_node import CreateNode
from .create_project import CreateProject
from .create_supplementary_task import CreateSupplementaryTask
from .end_admin_session import EndAdminSession
from .get_current_principal import GetCurrentPrincipal
from .get_node import GetNode
from .get_reference import GetReference
from .knowledge_base_commands import (CreateKnowledgeBase, GetKnowledgeBasePage, GetKnowledgeBaseToc,
                                      GetNodeKnowledgeBaseWhitelist, ListKnowledgeBases, SearchKnowledgeBase,
                                      SetKnowledgeBaseExposure, SetKnowledgeBaseWorkerDefault,
                                      SetNodeKnowledgeBaseWhitelist, WriteKnowledgeBasePage)
from .knowledge_base_proposals import (ListKnowledgeBaseProposals, MergeKnowledgeBaseProposal,
                                       ProposeKnowledgeBaseEntry, RejectKnowledgeBaseProposal)
from .list_ancestors import ListAncestors
from .list_children import ListChildren
from .list_nodes_by_state import ListNodesByState
from .list_node_content import ListNodeContent
from .list_ready_children import ListReadyChildren
from .get_review import GetReview
from .get_session_brief import GetSessionBrief
from .list_reviews import ListReviews
from .override_review import OverrideReview
from .release_review import ReleaseReview
from .submit_review_verdict import SubmitReviewVerdict
from .take_review import TakeReview
from .search_references import SearchReferences
from .supersede_reference import SupersedeReference
from .load_into_reader import LoadIntoReader
from .mint_credential import MintCredential
from .mint_quote_key import MintQuoteKey
from .move_node import MoveNode
from .read_reference_lines import ReadReferenceLines
from .reader_view import ReaderGet, ReaderJson, ReaderLines, ReaderSearch, ReaderToc
from .register_agent import RegisterAgent
from .render_citation import RenderCitation
from .replace_node_content import ReplaceNodeContent
from .revoke_credential import RevokeCredential
from .rotate_credential import RotateCredential
from .set_content_status import SetContentStatus
from .set_node_state import SetNodeState
from .start_admin_session import StartAdminSession
from .store_captured_evidence import StoreCapturedEvidence
from .store_user_exchange import StoreUserExchange
from .system_halt import GetHaltState, HaltSystem, UnhaltSystem
from .update_node import UpdateNode

CORE_ROUTES = {
    ("POST", "/admin/sessions"): StartAdminSession,
    ("DELETE", "/admin/sessions"): EndAdminSession,
    ("POST", "/admin/halt"): HaltSystem,             # build log #68
    ("POST", "/admin/unhalt"): UnhaltSystem,
    ("GET", "/admin/halt"): GetHaltState,
    ("GET", "/me"): GetCurrentPrincipal,
    ("POST", "/credentials"): MintCredential,
    ("POST", "/credentials/quote-key"): MintQuoteKey,
    ("POST", "/credentials/{credential_id}/revoke"): RevokeCredential,
    ("POST", "/credentials/{credential_id}/rotate"): RotateCredential,
    ("POST", "/agents"): RegisterAgent,
    ("POST", "/projects"): CreateProject,
    ("POST", "/nodes"): CreateNode,
    ("GET", "/nodes"): ListNodesByState,
    ("GET", "/nodes/{node_id}"): GetNode,
    ("GET", "/nodes/{node_id}/children"): ListChildren,
    ("GET", "/nodes/{node_id}/ancestors"): ListAncestors,
    ("GET", "/nodes/{node_id}/ready-children"): ListReadyChildren,
    ("PATCH", "/nodes/{node_id}"): UpdateNode,
    ("POST", "/nodes/{node_id}/move"): MoveNode,
    ("POST", "/nodes/{node_id}/state"): SetNodeState,
    ("POST", "/nodes/{node_id}/assign"): AssignTask,
    ("POST", "/nodes/{node_id}/supplementary"): CreateSupplementaryTask,
    ("POST", "/nodes/{node_id}/gap-check"): CheckTaskGaps,              # roadmap step 12
    ("POST", "/nodes/{node_id}/content"): AddNodeContent,
    ("PUT", "/nodes/{node_id}/content/{item}"): ReplaceNodeContent,                 # build log #139
    ("GET", "/nodes/{node_id}/content"): ListNodeContent,            # build log #88
    ("POST", "/nodes/{node_id}/content/{item}/status"): SetContentStatus,           # build log #89, #139
    ("GET", "/nodes/{node_id}/context"): AssembleNodeContext,
    ("GET", "/nodes/{node_id}/brief"): GetSessionBrief,             # build log #72
    # the node tree as one GSN argument (05-spec-gsn-node-tree.md, build log #124)
    ("POST", "/nodes/{node_id}/submit"): SubmitNode,
    ("GET", "/projects/{project_id}/argument"): GetProjectArgument,
    ("POST", "/projects/{project_id}/argument/links"): LinkArgument,
    ("POST", "/projects/{project_id}/argument/links/remove"): UnlinkArgument,
    # content review (05-spec-citation-enforcement-and-review.md "Routes")
    ("GET", "/reviews"): ListReviews,
    ("POST", "/reviews/take"): TakeReview,
    ("GET", "/reviews/{review_id}"): GetReview,
    ("POST", "/reviews/{review_id}/verdict"): SubmitReviewVerdict,
    ("POST", "/reviews/{review_id}/release"): ReleaseReview,
    ("POST", "/reviews/{review_id}/override"): OverrideReview,               # build log #142
    # knowledge bases (roadmap step 12)
    ("POST", "/knowledge-bases"): CreateKnowledgeBase,
    ("GET", "/knowledge-bases"): ListKnowledgeBases,
    ("POST", "/knowledge-bases/{kb_id}/exposure"): SetKnowledgeBaseExposure,
    ("POST", "/knowledge-bases/{kb_id}/worker-default"): SetKnowledgeBaseWorkerDefault,
    ("PUT", "/nodes/{node_id}/kb-whitelist"): SetNodeKnowledgeBaseWhitelist,
    ("GET", "/nodes/{node_id}/kb-whitelist"): GetNodeKnowledgeBaseWhitelist,
    ("GET", "/knowledge-bases/{kb_id}/toc"): GetKnowledgeBaseToc,
    ("GET", "/knowledge-bases/{kb_id}/pages/{page_id}"): GetKnowledgeBasePage,
    ("POST", "/knowledge-bases/{kb_id}/pages"): WriteKnowledgeBasePage,
    ("GET", "/knowledge-bases/{kb_id}/search"): SearchKnowledgeBase,
    ("POST", "/knowledge-bases/{kb_id}/proposals"): ProposeKnowledgeBaseEntry,
    ("GET", "/projects/{project_id}/kb-proposals"): ListKnowledgeBaseProposals,
    ("POST", "/nodes/{node_id}/content/{item}/kb-merge"): MergeKnowledgeBaseProposal,
    ("POST", "/nodes/{node_id}/content/{item}/kb-reject"): RejectKnowledgeBaseProposal,
}

REFERENCE_ROUTES = {
    ("POST", "/reader/load"): LoadIntoReader,
    ("GET", "/reader/{reader_id}/toc"): ReaderToc,
    ("GET", "/reader/{reader_id}/get"): ReaderGet,
    ("POST", "/reader/search"): ReaderSearch,
    ("POST", "/reader/{reader_id}/json"): ReaderJson,
    ("GET", "/reader/{reader_id}/lines"): ReaderLines,
    ("POST", "/reader/cite"): CiteCacheItem,
    ("GET", "/references/search"): SearchReferences,
    ("GET", "/references/{reference_id}"): GetReference,
    ("GET", "/references/{reference_id}/lines"): ReadReferenceLines,
    ("POST", "/references/{reference_id}/supersede"): SupersedeReference,      # build log #100
    ("POST", "/references/render"): RenderCitation,
    ("POST", "/references/user-exchange"): StoreUserExchange,
    ("POST", "/references/captured"): StoreCapturedEvidence,        # build log #153
}

ROUTES = {**CORE_ROUTES, **REFERENCE_ROUTES}
