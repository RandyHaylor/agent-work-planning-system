"""PlanningApiClient: facade, one thin method per route; each builds the request and hands it to HttpTransport."""
from __future__ import annotations

import base64
import dataclasses
from pathlib import Path
from typing import Any, Optional, Union

import httpx

from planning_system.capture_signing import CAPTURE_PATHS

from .client_settings import tls_verify_for
from .http_transport import HttpTransport
from .interface import PlanningApiClientInterface
from .types import ClientSettings


class PlanningApiClient(PlanningApiClientInterface):

    def __init__(self, settings: ClientSettings, transport: Optional[httpx.BaseTransport] = None):
        self._settings = settings
        self._http = HttpTransport(settings, transport)

    def with_token(self, token):
        return PlanningApiClient(dataclasses.replace(self._settings, token=token), self._http.raw_transport)

    @property
    def tls_verify(self) -> Union[str, bool]:
        return tls_verify_for(self._settings)

    def _call(self, method: str, path: str, json: Any = None, params: Optional[dict] = None) -> Any:
        return self._http.request(method, path, json=json, params=params, sign_capture=path in CAPTURE_PATHS)

    # auth / identity
    def start_admin_session(self, password):
        return self._call("POST", "/admin/sessions", {"password": password})

    def end_admin_session(self):
        return self._call("DELETE", "/admin/sessions")

    def me(self):
        return self._call("GET", "/me")

    def mint_credential(self, role, project_id, scope_node_id, agent_id):
        return self._call("POST", "/credentials", {"role": role, "project_id": project_id,
                                                   "scope_node_id": scope_node_id, "agent_id": agent_id})

    def mint_quote_key(self, install_label):
        return self._call("POST", "/credentials/quote-key", {"install_label": install_label})

    def revoke_credential(self, credential_id):
        return self._call("POST", f"/credentials/{credential_id}/revoke")

    def rotate_credential(self, credential_id):
        return self._call("POST", f"/credentials/{credential_id}/rotate")

    def register_agent(self, agent_id, **metadata):
        return self._call("POST", "/agents", {"agent_id": agent_id, **metadata})

    # tree
    def create_project(self, title, context_summary):
        return self._call("POST", "/projects", {"title": title, "context_summary": context_summary})

    def create_node(self, parent_id, title, level_label, context_summary, labels=(), depends_on=None,
                    position=None, goal_statement=""):
        return self._call("POST", "/nodes", {
            "parent_id": parent_id, "title": title, "level_label": level_label,
            "context_summary": context_summary, "labels": list(labels or ()),
            "depends_on": None if depends_on is None else list(depends_on), "position": position,
            "goal_statement": goal_statement or ""})

    def nodes_by_state(self, project_id, state):
        return self._call("GET", "/nodes", params={"project_id": project_id, "state": state})

    def get_node(self, node_id):
        return self._call("GET", f"/nodes/{node_id}")

    def children(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/children")

    def ancestors(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/ancestors")

    def ready_children(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/ready-children")

    def update_node(self, node_id, **fields):
        return self._call("PATCH", f"/nodes/{node_id}", fields)

    def move_node(self, node_id, new_parent_id, position):
        return self._call("POST", f"/nodes/{node_id}/move", {"new_parent_id": new_parent_id, "position": position})

    def set_state(self, node_id, state):
        return self._call("POST", f"/nodes/{node_id}/state", {"state": state})

    def assign(self, node_id, agent_id, branch=None):
        body = {"agent_id": agent_id, **({"branch": branch} if branch else {})}
        return self._call("POST", f"/nodes/{node_id}/assign", body)

    def create_supplementary_task(self, node_id, kind, title, context_summary, goal_statement="", challenges=None):
        return self._call("POST", f"/nodes/{node_id}/supplementary", _without_none(
            {"kind": kind, "title": title, "context_summary": context_summary, "goal_statement": goal_statement or "",
             "challenges": challenges}))

    def add_content(self, node_id, text, tags=(), gsn_type=None, references=None, under=None):
        return self._call("POST", f"/nodes/{node_id}/content", _without_none(
            {"text": text, "tags": list(tags or ()), "type": gsn_type, "references": references, "under": under}))

    def replace_content(self, node_id, item, text, gsn_type=None, references=None, under=None):
        return self._call("PUT", f"/nodes/{node_id}/content/{item}", _without_none(
            {"text": text, "type": gsn_type, "references": references, "under": under}))

    def content_list(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/content")

    def resolve_content(self, node_id, item, note, tags=(), gsn_type=None, references=None):
        return self._content_status(node_id, item, "resolved", note, tags, gsn_type, references)

    def withdraw_content(self, node_id, item, note, tags=(), gsn_type=None, references=None):
        return self._content_status(node_id, item, "withdrawn", note, tags, gsn_type, references)

    def _content_status(self, node_id, item, status, note, tags, gsn_type, references):
        return self._call("POST", f"/nodes/{node_id}/content/{item}/status", _without_none(
            {"status": status, "note": note, "tags": list(tags or ("note",)), "type": gsn_type,
             "references": references}))

    def submit_node(self, node_id):
        return self._call("POST", f"/nodes/{node_id}/submit")

    def gap_check(self, node_id):
        return self._call("POST", f"/nodes/{node_id}/gap-check")

    # knowledge bases (roadmap step 12)
    def create_knowledge_base(self, title, summary):
        return self._call("POST", "/knowledge-bases", {"title": title, "summary": summary})

    def list_knowledge_bases(self):
        return self._call("GET", "/knowledge-bases")

    def set_knowledge_base_exposure(self, kb_id, project_id, exposed=True):
        return self._call("POST", f"/knowledge-bases/{kb_id}/exposure", {"project_id": project_id, "exposed": exposed})

    def set_knowledge_base_worker_default(self, kb_id, project_id, on=True):
        return self._call("POST", f"/knowledge-bases/{kb_id}/worker-default", {"project_id": project_id, "on": on})

    def set_node_knowledge_base_whitelist(self, node_id, kb_ids):
        return self._call("PUT", f"/nodes/{node_id}/kb-whitelist", {"kb_ids": list(kb_ids)})

    def node_knowledge_base_whitelist(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/kb-whitelist")

    def knowledge_base_toc(self, kb_id):
        return self._call("GET", f"/knowledge-bases/{kb_id}/toc")

    def knowledge_base_page(self, kb_id, page_id):
        return self._call("GET", f"/knowledge-bases/{kb_id}/pages/{page_id}")

    def write_knowledge_base_page(self, kb_id, title, summary, text, parent_id=None, page_id=None):
        return self._call("POST", f"/knowledge-bases/{kb_id}/pages", {
            "title": title, "summary": summary, "text": text, "parent_id": parent_id, "page_id": page_id})

    def search_knowledge_base(self, kb_id, terms):
        return self._call("GET", f"/knowledge-bases/{kb_id}/search", params={"terms": terms})

    def propose_knowledge_base_entry(self, kb_id, node_id, title, summary, text, page_id=None):
        return self._call("POST", f"/knowledge-bases/{kb_id}/proposals", {
            "node_id": node_id, "title": title, "summary": summary, "text": text, "page_id": page_id})

    def knowledge_base_proposals(self, project_id):
        return self._call("GET", f"/projects/{project_id}/kb-proposals")

    def merge_knowledge_base_proposal(self, node_id, item, parent_id=None, page_id=None, title=None, summary=None):
        return self._call("POST", f"/nodes/{node_id}/content/{item}/kb-merge", {
            "parent_id": parent_id, "page_id": page_id, "title": title, "summary": summary})

    def reject_knowledge_base_proposal(self, node_id, item, note):
        return self._call("POST", f"/nodes/{node_id}/content/{item}/kb-reject", {"note": note})

    def argument_show(self, project_id):
        return self._call("GET", f"/projects/{project_id}/argument")

    def argument_link(self, project_id, source, target, relationship):
        return self._call("POST", f"/projects/{project_id}/argument/links",
                          {"relationship": relationship, "source": source, "target": target})

    def argument_unlink(self, project_id, source, target, relationship):
        return self._call("POST", f"/projects/{project_id}/argument/links/remove",
                          {"relationship": relationship, "source": source, "target": target})

    def context(self, node_id):
        return self._call("GET", f"/nodes/{node_id}/context")

    def brief(self, node_id, role="worker"):
        return self._call("GET", f"/nodes/{node_id}/brief", params={"role": role})

    # reader + references
    def reader_load(self, *, url=None, file_path=None, search_terms=None, strategy=None, line_start=None,
                    line_count=None):
        body = {"url": url, "search_terms": search_terms, "strategy": strategy,
                "line_start": line_start, "line_count": line_count}
        if file_path is not None:
            path = Path(file_path)
            body.update(file_name=path.name, file_base64=base64.b64encode(path.read_bytes()).decode("ascii"))
        return self._call("POST", "/reader/load", {k: v for k, v in body.items() if v is not None})

    def reader_toc(self, reader_id):
        return self._call("GET", f"/reader/{reader_id}/toc")

    def reader_get(self, reader_id, **params):
        return self._call("GET", f"/reader/{reader_id}/get", params=params)

    def reader_search(self, terms, ids=(), **opts):
        return self._call("POST", "/reader/search", {"terms": terms, "ids": list(ids or ()), **opts})

    def reader_json(self, reader_id, flags):
        return self._call("POST", f"/reader/{reader_id}/json", {"flags": list(flags or ())})

    def reader_lines(self, reader_id, start, end):
        return self._call("GET", f"/reader/{reader_id}/lines", params={"start": start, "end": end})

    def reader_cite(self, reader_id, start_line, end_line):
        return self._call("POST", "/reader/cite", {"id": reader_id, "start_line": start_line, "end_line": end_line})

    def get_reference(self, reference_id):
        return self._call("GET", f"/references/{reference_id}")

    def reference_lines(self, reference_id, start=None, end=None):
        return self._call("GET", f"/references/{reference_id}/lines", params={"start": start, "end": end})

    def render_citation(self, citation):
        return self._call("POST", "/references/render", {"citation": citation})

    def store_user_exchange(self, session_id, user_message, pre_text, captured_at):
        return self._call("POST", "/references/user-exchange",
                          {"session_id": session_id, "user_message": user_message, "pre_text": pre_text,
                           "captured_at": captured_at})

    def store_captured_evidence(self, origin, text, metadata, owner):
        return self._call("POST", "/references/captured",
                          {"origin": origin, "text": text, "metadata": dict(metadata), "owner": owner})

    def search_references(self, query, limit=10):
        return self._call("GET", "/references/search", params={"q": query, "limit": limit})

    def supersede_reference(self, project_id, old_reference_id, new_reference_id):
        return self._call("POST", f"/references/{old_reference_id}/supersede",
                          {"project_id": project_id, "new_reference_id": new_reference_id})

    # content reviews
    def list_reviews(self, project_id, status=None, node_id=None):
        return self._call("GET", "/reviews", params={"project_id": project_id, "status": status, "node_id": node_id})

    def get_review(self, review_id):
        return self._call("GET", f"/reviews/{review_id}")

    def take_review(self, project_id):
        return self._call("POST", "/reviews/take", {"project_id": project_id}) or None   # 204 -> ""

    def submit_review_verdict(self, review_id, passed, reason, suggested_title=None, findings=(), reviewed_with=None):
        body = {"passed": passed, "reason": reason, "suggested_title": suggested_title,
                "findings": list(findings or ())}
        if reviewed_with is not None:
            body["reviewed_with"] = reviewed_with
        return self._call("POST", f"/reviews/{review_id}/verdict", body)

    def release_review(self, review_id):
        return self._call("POST", f"/reviews/{review_id}/release")

    def override_review(self, review_id, note):
        return self._call("POST", f"/reviews/{review_id}/override", {"note": note})

    # server halt (build log #68)
    def halt_server(self, project_id=None, reason=""):
        return self._call("POST", "/admin/halt", {"project_id": project_id, "reason": reason})

    def unhalt_server(self, project_id=None):
        return self._call("POST", "/admin/unhalt", {"project_id": project_id})

    def halt_status(self):
        return self._call("GET", "/admin/halt")

    # guidance
    def guidance(self, role, node_id=None):
        return self._call("GET", f"/guidance/{role}", params=None if node_id is None else {"node_id": node_id})

    def preset_choice(self, node_id, role="worker"):
        return self._call("GET", f"/guidance/{role}/preset", params={"node_id": node_id})

    def guidance_templates(self):
        return self._call("GET", "/guidance/templates")

    def guidance_rules(self):
        return self._call("GET", "/guidance/rules")


def _without_none(body: dict) -> dict:
    return {key: value for key, value in body.items() if value is not None}
