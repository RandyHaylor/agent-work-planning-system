"""Public interface of api_client: one thin method per route in planning/BUILD-PLAN.md.

Responses are plain dicts/lists (the server's JSON). Errors: contract NotFound / Forbidden / Invalid
for 404 / 403 / 422, ApiError for any other failure status.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

Json = Union[dict, list]


class PlanningApiClientInterface(ABC):

    @abstractmethod
    def with_token(self, token: Optional[str]) -> "PlanningApiClientInterface":
        """Same settings and transport, different Bearer token."""

    @property
    @abstractmethod
    def tls_verify(self) -> Union[str, bool]:
        """What httpx `verify` is set to: the CA cert path; False only for localhost with no cert; else True."""

    # auth / identity
    @abstractmethod
    def start_admin_session(self, password: str) -> dict: ...          # POST /admin/sessions

    @abstractmethod
    def end_admin_session(self) -> dict: ...                           # DELETE /admin/sessions

    @abstractmethod
    def me(self) -> dict: ...                                          # GET /me

    @abstractmethod
    def mint_credential(self, role: str, project_id: int, scope_node_id: Optional[int],
                        agent_id: str) -> dict: ...                     # POST /credentials

    @abstractmethod
    def mint_quote_key(self, install_label: str) -> dict: ...          # POST /credentials/quote-key

    @abstractmethod
    def revoke_credential(self, credential_id: str) -> dict: ...       # POST /credentials/{id}/revoke

    @abstractmethod
    def rotate_credential(self, credential_id: str) -> dict: ...       # POST /credentials/{id}/rotate

    @abstractmethod
    def register_agent(self, agent_id: str, **metadata: Any) -> dict: ...  # POST /agents

    # tree
    @abstractmethod
    def create_project(self, title: str, context_summary: str) -> dict: ...  # POST /projects

    @abstractmethod
    def create_node(self, parent_id: int, title: str, level_label: str, context_summary: str,
                    labels: Sequence[str] = (), depends_on: Optional[Sequence[int]] = None,
                    position: Optional[int] = None, goal_statement: str = "") -> dict: ...  # POST /nodes

    @abstractmethod
    def nodes_by_state(self, project_id: int, state: str) -> list: ...  # GET /nodes?project_id=&state=

    @abstractmethod
    def get_node(self, node_id: int) -> dict: ...                      # GET /nodes/{id}

    @abstractmethod
    def children(self, node_id: int) -> list: ...                      # GET /nodes/{id}/children

    @abstractmethod
    def ancestors(self, node_id: int) -> list: ...                     # GET /nodes/{id}/ancestors

    @abstractmethod
    def ready_children(self, node_id: int) -> list: ...                # GET /nodes/{id}/ready-children

    @abstractmethod
    def update_node(self, node_id: int, **fields: Any) -> dict: ...    # PATCH /nodes/{id}

    @abstractmethod
    def move_node(self, node_id: int, new_parent_id: int, position: int) -> dict: ...  # POST /nodes/{id}/move

    @abstractmethod
    def set_state(self, node_id: int, state: str) -> dict: ...         # POST /nodes/{id}/state

    @abstractmethod
    def assign(self, node_id: int, agent_id: str, branch: Optional[str] = None) -> dict:
        """POST /nodes/{id}/assign; no branch -> the server names the task's own branch (build log #91)."""

    @abstractmethod
    def create_supplementary_task(self, node_id: int, kind: str, title: str, context_summary: str,
                                  goal_statement: str = "", challenges: Optional[str] = None) -> dict:
        """POST /nodes/{id}/supplementary; challenges: the element an escalation disputes (a GSN Challenge)."""

    @abstractmethod
    def add_content(self, node_id: int, text: str, tags: Iterable[str] = (), gsn_type: Optional[str] = None,
                    references: Optional[list] = None, under: Optional[str] = None) -> dict:
        """POST /nodes/{id}/content. gsn_type: a planner's or admin's GSN element (a draft until the node is
        submitted); none for a worker's proposal. references: each the inline reference JSON (dict) or "[id:a-b]"."""

    @abstractmethod
    def replace_content(self, node_id: int, item: str, text: str, gsn_type: Optional[str] = None,
                        references: Optional[list] = None, under: Optional[str] = None) -> dict:
        """PUT /nodes/{id}/content/{item}; item: an element id or a proposal's number (`item` in content_list,
        build log #139). None keeps the element's type, references and place."""

    @abstractmethod
    def content_list(self, node_id: int) -> list: ...                  # GET /nodes/{id}/content (build log #88)

    @abstractmethod
    def resolve_content(self, node_id: int, item: str, note: str, tags: Iterable[str] = ("note",),
                        gsn_type: Optional[str] = None, references: Optional[list] = None) -> dict:
        """POST /nodes/{id}/content/{item}/status (#89); the note is the caller's item (typed for a planner)."""

    @abstractmethod
    def withdraw_content(self, node_id: int, item: str, note: str, tags: Iterable[str] = ("note",),
                         gsn_type: Optional[str] = None, references: Optional[list] = None) -> dict:
        """POST /nodes/{id}/content/{item}/status (#89)."""

    # the project's GSN argument (build log #124)
    @abstractmethod
    def submit_node(self, node_id: int) -> dict:
        """POST /nodes/{id}/submit: every draft part of the node goes up for review -> {node_id, review_ids}."""

    # knowledge bases (roadmap step 12): separate from projects, exposed to them; read by toc and drill down
    @abstractmethod
    def create_knowledge_base(self, title: str, summary: str) -> dict: ...       # POST /knowledge-bases (admin)

    @abstractmethod
    def list_knowledge_bases(self) -> list: ...                                 # GET /knowledge-bases

    @abstractmethod
    def set_knowledge_base_exposure(self, kb_id: int, project_id: int, exposed: bool = True) -> dict:
        """POST /knowledge-bases/{id}/exposure (admin)."""

    @abstractmethod
    def set_knowledge_base_worker_default(self, kb_id: int, project_id: int, on: bool = True) -> dict:
        """POST /knowledge-bases/{id}/worker-default (the project's planner or the admin)."""

    @abstractmethod
    def set_node_knowledge_base_whitelist(self, node_id: int, kb_ids: list) -> dict:
        """PUT /nodes/{id}/kb-whitelist ([] removes it)."""

    @abstractmethod
    def node_knowledge_base_whitelist(self, node_id: int) -> dict: ...       # GET /nodes/{id}/kb-whitelist

    @abstractmethod
    def knowledge_base_toc(self, kb_id: int) -> dict: ...                       # GET /knowledge-bases/{id}/toc

    @abstractmethod
    def knowledge_base_page(self, kb_id: int, page_id: int) -> dict: ...

    @abstractmethod
    def write_knowledge_base_page(self, kb_id: int, title: str, summary: str, text: str,
                                  parent_id: Optional[int] = None, page_id: Optional[int] = None) -> dict: ...

    @abstractmethod
    def search_knowledge_base(self, kb_id: int, terms: str) -> dict: ...

    @abstractmethod
    def propose_knowledge_base_entry(self, kb_id: int, node_id: int, title: str, summary: str, text: str,
                                     page_id: Optional[int] = None) -> dict: ...

    @abstractmethod
    def knowledge_base_proposals(self, project_id: int) -> list: ...           # GET /projects/{id}/kb-proposals

    @abstractmethod
    def merge_knowledge_base_proposal(self, node_id: int, item: str, parent_id: Optional[int] = None,
                                      page_id: Optional[int] = None, title: Optional[str] = None,
                                      summary: Optional[str] = None) -> dict: ...

    @abstractmethod
    def reject_knowledge_base_proposal(self, node_id: int, item: str, note: str) -> dict: ...

    @abstractmethod
    def gap_check(self, node_id: int) -> dict:
        """POST /nodes/{id}/gap-check: the gap check of the task's current worker brief (opened when there is none)
        -> {review_id, node_id, status, gaps, reason, override_note} (roadmap step 12)."""

    @abstractmethod
    def argument_show(self, project_id: int) -> dict: ...              # GET /projects/{id}/argument

    @abstractmethod
    def argument_link(self, project_id: int, source: str, target: str, relationship: str) -> dict: ...
    # POST /projects/{id}/argument/links

    @abstractmethod
    def argument_unlink(self, project_id: int, source: str, target: str, relationship: str) -> dict: ...
    # POST /projects/{id}/argument/links/remove

    @abstractmethod
    def context(self, node_id: int) -> dict: ...                       # GET /nodes/{id}/context

    @abstractmethod
    def brief(self, node_id: int, role: str = "worker") -> dict:
        """GET /nodes/{id}/brief?role=: {"node_id", "role", "text"}, a session's short start prompt (log #72)."""

    # reader + references
    @abstractmethod
    def reader_load(self, *, url: Optional[str] = None, file_path: Optional[Path] = None,
                    search_terms: Optional[str] = None, strategy: Optional[str] = None,
                    line_start: Optional[int] = None, line_count: Optional[int] = None) -> list:
        """POST /reader/load; file_path is read and sent as file_name + file_base64."""

    @abstractmethod
    def reader_toc(self, reader_id: str) -> Json: ...                  # GET /reader/{id}/toc

    @abstractmethod
    def reader_get(self, reader_id: str, **params: Any) -> Json: ...   # GET /reader/{id}/get

    @abstractmethod
    def reader_search(self, terms: str, ids: Sequence[str] = (), **opts: Any) -> Json: ...  # POST /reader/search

    @abstractmethod
    def reader_json(self, reader_id: str, flags: Sequence[str]) -> Json: ...  # POST /reader/{id}/json

    @abstractmethod
    def reader_lines(self, reader_id: str, start: int, end: int) -> Json: ...  # GET /reader/{id}/lines

    @abstractmethod
    def reader_cite(self, reader_id: str, start_line: int, end_line: int) -> dict: ...  # POST /reader/cite

    @abstractmethod
    def get_reference(self, reference_id: str) -> dict: ...  # GET /references/{id}: newest version (+ note)

    @abstractmethod
    def reference_lines(self, reference_id: str, start: Optional[int] = None,
                        end: Optional[int] = None) -> Json: ...        # GET /references/{id}/lines

    @abstractmethod
    def render_citation(self, citation: str) -> dict: ...              # POST /references/render

    @abstractmethod
    def store_user_exchange(self, session_id: str, user_message: str, pre_text: str, captured_at: str) -> dict:
        """POST /references/user-exchange (quote key only). captured_at: when the user said it (ISO 8601 with a
        time zone)."""

    @abstractmethod
    def store_captured_evidence(self, origin: str, text: str, metadata: dict, owner: str) -> dict:
        """POST /references/captured (quote key only, build log #153): a commit / repo_file / command_run /
        agent_text copy the local client captured -> {reference_id, citation (every line), provenance, ...}."""

    # references search + document supersede (build log #100)
    @abstractmethod
    def search_references(self, query: str, limit: int = 10) -> list: ...       # GET /references/search

    @abstractmethod
    def supersede_reference(self, project_id: int, old_reference_id: str, new_reference_id: str) -> dict: ...
    # POST /references/{old}/supersede {project_id, new_reference_id} -> {old, new, review_ids}

    # content reviews (05-spec-citation-enforcement-and-review.md "Routes")
    @abstractmethod
    def list_reviews(self, project_id: int, status: Optional[str] = None,
                     node_id: Optional[int] = None) -> list: ...       # GET /reviews?project_id=&status=&node_id=

    @abstractmethod
    def get_review(self, review_id: str) -> dict: ...                  # GET /reviews/{id}

    @abstractmethod
    def take_review(self, project_id: int) -> Optional[dict]:
        """POST /reviews/take: the review packet, or None when nothing is pending (204)."""

    @abstractmethod
    def submit_review_verdict(self, review_id: str, passed: bool, reason: str,
                              suggested_title: Optional[str] = None, findings: Sequence[str] = (),
                              reviewed_with: Optional[dict] = None) -> dict:
        """POST /reviews/{id}/verdict. reviewed_with: {backend, model, profile, granularity, prompt_version}."""

    @abstractmethod
    def release_review(self, review_id: str) -> dict: ...              # POST /reviews/{id}/release

    @abstractmethod
    def override_review(self, review_id: str, note: str) -> dict:
        """POST /reviews/{id}/override {note}: admin only; a failed review stops gating (build log #142)."""

    # server halt (admin; build log #68). While halted every write and review hand-out raises Halted (423).
    @abstractmethod
    def halt_server(self, project_id: Optional[int] = None, reason: str = "") -> dict:
        """POST /admin/halt: the whole system (project_id None) or one project. Returns the halt state."""

    @abstractmethod
    def unhalt_server(self, project_id: Optional[int] = None) -> dict: ...   # POST /admin/unhalt

    @abstractmethod
    def halt_status(self) -> dict: ...                                 # GET /admin/halt

    # guidance
    @abstractmethod
    def guidance(self, role: str, node_id: Optional[int] = None) -> dict: ...   # GET /guidance/{role}[?node_id]

    @abstractmethod
    def preset_choice(self, node_id: int, role: str = "worker") -> dict: ...    # GET /guidance/{role}/preset?node_id

    @abstractmethod
    def guidance_templates(self) -> Json: ...                          # GET /guidance/templates

    @abstractmethod
    def guidance_rules(self) -> Json: ...                              # GET /guidance/rules
