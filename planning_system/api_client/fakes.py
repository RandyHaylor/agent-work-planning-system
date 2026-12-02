"""Fakes for api_client.

- FakePlanningServer: an in-memory server behind httpx.MockTransport implementing the BUILD-PLAN.md
  routes just enough for client tests. It records every request.
- FakePlanningApiClient: a minimal working PlanningApiClientInterface (stands in for the real client).
- RecordingPlanningApiClient: records each method call and returns a canned dict (no HTTP); for cli tests.
"""
from __future__ import annotations

import base64
import hashlib
import inspect
import itertools
import json as jsonlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, Union
from urllib.parse import urlparse

import httpx

from planning_system.capture_signing import CAPTURE_PATHS, sign_capture_request
from planning_system.errors import Conflict, Forbidden, Halted, Invalid, NotFound

from .interface import PlanningApiClientInterface
from .types import ApiError, ClientSettings, ServerUnreachable

NODE_STATES = ("open", "assigned", "in_progress", "done", "abandoned")


# --------------------------------------------------------------------------- fake server

@dataclass
class RecordedRequest:
    method: str
    path: str
    params: dict
    body: Any
    headers: dict
    content: bytes = b""          # the raw body (build log #158: capture requests are signed over it)


@dataclass
class FakePlanningServer:
    admin_password: str = "correct horse"
    requests: list = field(default_factory=list)

    def __post_init__(self) -> None:
        self._ids = itertools.count(1)
        self.tokens: dict[str, dict] = {}
        self.nodes: dict[int, dict] = {}
        self.content: dict[int, list] = {}
        self.references: dict[int, dict] = {}
        self.agents: dict[str, dict] = {}
        self.credentials: dict[int, dict] = {}
        self.reviews: dict[str, dict] = {}
        self.review_packets: dict[str, dict] = {}
        self.halt_state: dict = {"system": False, "projects": []}
        self.links: dict[int, list] = {}         # project id -> hand-added argument links
        self.gap_checks: dict[int, list] = {}    # node id -> the gap check answers still to give (step 12)
        self._fail_next: Optional[tuple[int, Any]] = None
        self._routes = self._build_routes()

    # ---- helpers for tests
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def issue_token(self, role: str = "admin", project_id: Optional[int] = None,
                    scope_node_id: Optional[int] = None, agent_id: Optional[str] = None) -> str:
        token = f"tok-{role}-{next(self._ids)}"
        self.tokens[token] = {"agent_id": agent_id, "role": role, "project_id": project_id,
                              "scope_node_id": scope_node_id}
        return token

    def fail_next(self, status: int, body: Any) -> None:
        self._fail_next = (status, body)

    def seed_project(self, title: str = "Project") -> dict:
        return self._new_node(None, title, "what we're doing", "summary", [], None)

    def seed_review(self, project_id: int, node_id: int, claim_text: str = "The user wants X [ref-1:1-1].",
                    citations: Optional[list] = None,
                    node_title: str = "Node", node_context_summary: str = "summary") -> dict:
        """Opens a pending review record (what the server does on an accepted content write)."""
        review_id = f"rev-{next(self._ids)}"
        content_reference_id = f"ref-{next(self._ids)}"
        self.reviews[review_id] = {
            "id": review_id, "project_id": project_id, "node_id": node_id,
            "content_reference_id": content_reference_id, "status": "pending",
            "reviewer": None, "taken_at": None, "reason": "", "suggested_title": None,
            "created_at": f"2026-11-25T00:00:{len(self.reviews):02d}+00:00", "decided_at": None}
        self.review_packets[review_id] = {
            "review_id": review_id, "node_title": node_title, "node_context_summary": node_context_summary,
            "claim_text": claim_text,
            "citations": citations if citations is not None else [{
                "citation": "[ref-1:1-1]", "origin": "user_exchange", "quoted_text": "I want X.",
                "pre_text": "Agent: what do you want?", "full_text": "I want X."}]}
        return self.reviews[review_id]

    def seed_gap_check(self, node_id: int, *states: dict) -> None:
        """The gap check answers for a node, one per call (the last repeats); each {status, gaps?, reason?}.
        Unseeded nodes answer passed (roadmap step 12)."""
        self.gap_checks[node_id] = list(states)

    def gap_check_for(self, node_id: int) -> dict:
        states = self.gap_checks.get(node_id) or [{"status": "passed"}]
        state = states.pop(0) if len(states) > 1 else states[0]
        return {"review_id": f"rev-gap-{node_id}", "node_id": node_id, "status": state["status"],
                "gaps": list(state.get("gaps", ())), "reason": state.get("reason", ""), "override_note": ""}

    # ---- request handling
    def handle(self, request: httpx.Request) -> httpx.Response:
        body = jsonlib.loads(request.content) if request.content else None
        self.requests.append(RecordedRequest(request.method, request.url.path,
                                             dict(request.url.params), body, dict(request.headers),
                                             bytes(request.content or b"")))
        if self._fail_next is not None:
            status, fail_body = self._fail_next
            self._fail_next = None
            return httpx.Response(status, json=fail_body)
        for method, pattern, needs_auth, handler in self._routes:
            match = re.fullmatch(pattern, request.url.path)
            if method == request.method and match:
                principal = self._principal(request)
                if needs_auth and principal is None:
                    return httpx.Response(403, json={"detail": "not authenticated"})
                if self._refused_while_halted(method, request.url.path, principal, body or {}):
                    return httpx.Response(423, json={"error": "Halted", "detail": "halted: writes are refused"})
                try:
                    result = handler(principal, body or {}, dict(request.url.params), *match.groups())
                except (KeyError, LookupError):
                    return httpx.Response(404, json={"detail": "not found"})
                except _Status as status:
                    return httpx.Response(status.code, json={"detail": status.detail})
                if result is NO_CONTENT:
                    return httpx.Response(204)
                return httpx.Response(200, json=result)
        return httpx.Response(404, json={"detail": "no such route"})

    def _refused_while_halted(self, method: str, path: str, principal: Optional[dict], body: dict) -> bool:
        """Server halt (build log #68), simplified: every non-GET except admin sessions and halt itself."""
        if method == "GET" or path in ("/admin/sessions", "/admin/halt", "/admin/unhalt"):
            return False
        if self.halt_state["system"]:
            return True
        project = (principal or {}).get("project_id") or body.get("project_id")
        return project is not None and int(project) in self.halt_state["projects"]

    def _halt(self, principal, body, query):
        if principal["role"] != "admin":
            raise _Status(403, "admin only")
        if body.get("project_id") is None:
            self.halt_state["system"] = True
        else:
            self.halt_state["projects"].append(int(body["project_id"]))
        return self._halt_view()

    def _unhalt(self, principal, body, query):
        if principal["role"] != "admin":
            raise _Status(403, "admin only")
        if body.get("project_id") is None:
            self.halt_state["system"] = False
        else:
            self.halt_state["projects"] = [p for p in self.halt_state["projects"] if p != int(body["project_id"])]
        return self._halt_view()

    def _halt_view(self) -> dict:
        return {"system": self.halt_state["system"], "projects": sorted(self.halt_state["projects"])}

    def _principal(self, request: httpx.Request) -> Optional[dict]:
        header = request.headers.get("authorization", "")
        return self.tokens.get(header.removeprefix("Bearer ").strip()) if header else None

    # ---- domain stand-ins
    def _new_node(self, parent_id, title, level_label, context_summary, labels, depends_on) -> dict:
        node_id = next(self._ids)
        node = {"id": node_id, "parent_id": parent_id, "title": title, "level_label": level_label,
                "context_summary": context_summary, "labels": list(labels or []),
                "depends_on": list(depends_on or []), "state": "open", "assignee": None, "branch": None}
        self.nodes[node_id] = node
        return node

    def _node(self, node_id) -> dict:
        return self.nodes[int(node_id)]

    def _build_routes(self) -> list:
        n = r"(\d+)"
        rid = r"([^/]+)"
        return [
            ("POST", "/admin/sessions", False, self._admin_session),
            ("DELETE", "/admin/sessions", True, lambda p, b, q: {"ended": True}),
            ("POST", "/admin/halt", True, self._halt),
            ("POST", "/admin/unhalt", True, self._unhalt),
            ("GET", "/admin/halt", True, lambda p, b, q: self._halt_view()),
            ("GET", "/me", True, lambda p, b, q: dict(p)),
            ("POST", "/credentials", True, self._mint),
            ("POST", "/credentials/quote-key", True, self._mint_quote_key),
            ("POST", f"/credentials/{n}/revoke", True, lambda p, b, q, i: {"id": int(i), "revoked": True}),
            ("POST", f"/credentials/{n}/rotate", True, lambda p, b, q, i: {"id": int(i), "token": f"rot-{i}"}),
            ("POST", "/agents", True, self._register_agent),
            ("POST", "/projects", True, lambda p, b, q: self._new_node(
                None, b["title"], "what we're doing", b["context_summary"], [], None)),
            ("POST", "/nodes", True, lambda p, b, q: self._new_node(
                self._node(b["parent_id"])["id"], b["title"], b["level_label"], b["context_summary"],
                b.get("labels"), b.get("depends_on"))),
            ("GET", "/nodes", True, lambda p, b, q: [x for x in self.nodes.values() if x["state"] == q.get("state")]),
            ("GET", f"/nodes/{n}", True, lambda p, b, q, i: self._node(i)),
            ("GET", f"/nodes/{n}/children", True, lambda p, b, q, i: self._children(i)),
            ("GET", f"/nodes/{n}/ancestors", True, lambda p, b, q, i: self._ancestors(i)),
            ("GET", f"/nodes/{n}/ready-children", True,
             lambda p, b, q, i: [c for c in self._children(i) if c["state"] == "open"]),
            ("PATCH", f"/nodes/{n}", True, lambda p, b, q, i: self._node(i).update(b) or self._node(i)),
            ("POST", f"/nodes/{n}/move", True, lambda p, b, q, i: self._node(i).update(
                parent_id=self._node(b["new_parent_id"])["id"]) or self._node(i)),
            ("POST", f"/nodes/{n}/state", True, self._set_state),
            ("POST", f"/nodes/{n}/assign", True, self._assign),
            ("POST", f"/nodes/{n}/supplementary", True, self._supplementary),
            ("POST", f"/nodes/{n}/content", True, self._add_content),
            ("PUT", f"/nodes/{n}/content/{rid}", True,
             lambda p, b, q, i, r: {"node_id": int(i), "item": r, "text": b["text"]}),
            ("GET", f"/nodes/{n}/content", True, lambda p, b, q, i: [
                {"status": "open", "status_note": None, **item, "review": None}
                for item in self.content.get(self._node(i)["id"], [])]),
            ("POST", f"/nodes/{n}/content/{rid}/status", True, self._set_content_status),
            ("GET", f"/nodes/{n}/context", True, lambda p, b, q, i: {
                "node": self._node(i), "context": f"context for {self._node(i)['title']}"}),
            ("GET", f"/nodes/{n}/brief", True, lambda p, b, q, i: {
                "node_id": int(i), "role": q.get("role", "worker"),
                "text": f"brief for {q.get('role', 'worker')} on {self._node(i)['title']}"}),
            ("POST", "/reader/load", True, self._reader_load),
            ("GET", f"/reader/{rid}/toc", True, lambda p, b, q, i: {"id": i, "toc": []}),
            ("GET", f"/reader/{rid}/get", True, lambda p, b, q, i: {"id": i, "params": q, "text": ""}),
            ("POST", "/reader/search", True, lambda p, b, q: {"terms": b["terms"], "hits": []}),
            ("POST", f"/reader/{rid}/json", True, lambda p, b, q, i: {"id": i, "flags": b["flags"]}),
            ("GET", f"/reader/{rid}/lines", True, lambda p, b, q, i: {"id": i, "lines": []}),
            ("POST", "/reader/cite", True, self._cite),
            ("GET", f"/references/{n}", True, lambda p, b, q, i: self.references[int(i)]),
            ("GET", f"/references/{n}/lines", True, lambda p, b, q, i: {"id": int(i), "lines": []}),
            ("POST", "/references/render", True, lambda p, b, q: {"citation": b["citation"], "text": ""}),
            ("POST", "/references/user-exchange", True, self._user_exchange),
            ("POST", "/references/captured", True, self._captured_evidence),
            ("POST", f"/nodes/{n}/submit", True, lambda p, b, q, i: {
                "node_id": self._node(i)["id"], "review_ids": [], "message": "submitted"}),
            ("POST", f"/nodes/{n}/gap-check", True, lambda p, b, q, i: self.gap_check_for(int(i))),
            ("GET", f"/projects/{n}/argument", True, self._argument_view),
            ("POST", f"/projects/{n}/argument/links", True, lambda p, b, q, i: self._link(i, b, add=True)),
            ("POST", f"/projects/{n}/argument/links/remove", True, lambda p, b, q, i: self._link(i, b, add=False)),
            ("GET", "/references/search", True, lambda p, b, q: [
                {"id": f"ref-{i}", "origin": "document", "locator": None, "preview": r.get("citation", "")}
                for i, r in self.references.items() if q["q"].lower() in str(r).lower()]),
            ("POST", f"/references/{rid}/supersede", True,
             lambda p, b, q, i: {"old_reference_id": i, "new_reference_id": b["new_reference_id"], "review_ids": []}),
            ("GET", "/reviews", True, self._list_reviews),
            ("POST", "/reviews/take", True, self._take_review),
            ("GET", f"/reviews/{rid}", True, lambda p, b, q, i: self.reviews[i]),
            ("POST", f"/reviews/{rid}/verdict", True, self._submit_verdict),
            ("POST", f"/reviews/{rid}/release", True, self._release_review),
            ("POST", f"/reviews/{rid}/override", True, self._override_review),
            ("GET", "/guidance/templates", True, lambda p, b, q: ["Planner", "Worker"]),
            ("GET", "/guidance/rules", True, lambda p, b, q: []),
            ("GET", f"/guidance/{rid}/preset", True, lambda p, b, q, role: {
                "node_id": int(q["node_id"]), "role": role, "preset": "Careful developer", "source": "default",
                "reason": "fake"}),
            ("GET", f"/guidance/{rid}", True, lambda p, b, q, role: {
                "role": role, "template": role.title(),
                "text": f"{role} guidance" + (f" for node {q['node_id']}" if (q or {}).get("node_id") else "")}),
        ]

    def _admin_session(self, principal, body, query):
        if body.get("password") != self.admin_password:
            raise _Status(403, "wrong password")
        return {"token": self.issue_token("admin")}

    def _mint(self, principal, body, query):
        credential_id = next(self._ids)
        token = self.issue_token(body["role"], body.get("project_id"), body.get("scope_node_id"),
                                 body.get("agent_id"))
        self.credentials[credential_id] = {"token": token, **body}
        return {"credential_id": credential_id, "token": token}

    def _mint_quote_key(self, principal, body, query):
        return {"credential_id": next(self._ids), "token": self.issue_token("quote_client")}

    def _register_agent(self, principal, body, query):
        self.agents[body["agent_id"]] = body
        return body

    def _children(self, node_id):
        self._node(node_id)
        return [x for x in self.nodes.values() if x["parent_id"] == int(node_id)]

    def _ancestors(self, node_id):
        chain, node = [], self._node(node_id)
        while node["parent_id"] is not None:
            node = self._node(node["parent_id"])
            chain.append(node)
        return chain

    def _set_state(self, principal, body, query, node_id):
        if body.get("state") not in NODE_STATES:
            raise _Status(422, "unknown state")
        self._node(node_id)["state"] = body["state"]
        return self._node(node_id)

    def _assign(self, principal, body, query, node_id):
        node = self._node(node_id)
        node.update(state="assigned", assignee=body["agent_id"], branch=body.get("branch") or f"task/{node['id']}")
        token = self.issue_token("worker", principal.get("project_id"), node["id"], body["agent_id"])
        return {"node": node, "worker_token": token}

    def _supplementary(self, principal, body, query, node_id):
        node = self._node(node_id)
        new = self._new_node(node["parent_id"], body["title"], body["kind"], body["context_summary"], [], None)
        node["depends_on"].append(new["id"])
        return new

    def _add_content(self, principal, body, query, node_id):
        items = self.content.setdefault(int(node_id), [])
        item = {"node_id": self._node(node_id)["id"], "item": str(len(items)), "reference_id": next(self._ids),
                "text": body["text"], "tags": body.get("tags", []),
                "author": principal.get("agent_id") or principal.get("role")}
        items.append(item)
        return item

    def _set_content_status(self, principal, body, query, node_id, name):
        """Build log #89, simplified: the note becomes the caller's own item; the target item (#139: named by its
        `item`) is closed."""
        items = self.content.get(self._node(node_id)["id"], [])
        item = next((i for i in items if i["item"] == name), None)
        if item is None:
            raise KeyError(name)
        if item.get("status", "open") != "open" or not body.get("note", "").strip():
            raise _Status(422, "already closed or no note")
        note = self._add_content(principal, {"text": body["note"], "tags": body.get("tags", [])}, query,
                                 node_id)
        item.update(status=body["status"], status_note=note["reference_id"])
        return {"item": item, "note": note}

    def _reader_load(self, principal, body, query):
        source = body.get("url") or body.get("file_name") or body.get("search_terms")
        return [{"cache_id": f"c{next(self._ids)}", "toc": [], "strategy_used": body.get("strategy") or "auto",
                 "metadata": {"source": source}}]

    def _cite(self, principal, body, query):
        reference_id = next(self._ids)
        citation = f"[{body['id']}:{body['start_line']}-{body['end_line']}]"
        self.references[reference_id] = {"id": reference_id, "citation": citation}
        return {"reference_id": reference_id, "citation": citation}

    def _user_exchange(self, principal, body, query):
        if principal["role"] != "quote_client":
            raise _Status(403, "quote key only")
        digest = hashlib.sha256(f"{body['user_message']}\0{body['pre_text']}".encode()).hexdigest()
        # same layout rule as the server (references user_exchange_layout, build log #78)
        before = len(f"{body['pre_text']}\n".splitlines()) if body["pre_text"] else 0
        lines = f"{before + 1}-{before + max(1, len(body['user_message'].splitlines()))}"
        for reference in self.references.values():
            if reference.get("hash") == digest:
                return {"reference_id": reference["id"], "citation": f"[{reference['id']}:{lines}]"}
        reference_id = next(self._ids)
        self.references[reference_id] = {"id": reference_id, "hash": digest, **body}
        return {"reference_id": reference_id, "citation": f"[{reference_id}:{lines}]"}

    def _captured_evidence(self, principal, body, query):
        """Build log #153, simplified: quote key only; a new reference each time; every line cited."""
        if principal["role"] != "quote_client":
            raise _Status(403, "quote key only")
        reference_id = next(self._ids)
        self.references[reference_id] = {"id": reference_id, **body}
        lines = max(1, len(body["text"].splitlines()))
        return {"reference_id": reference_id, "citation": f"[{reference_id}:1-{lines}]",
                "provenance": f"{body['origin']} captured by the local client for {body['owner']}"}

    # ---- the project's GSN argument (build log #124), simplified: node Goals and hand links only, no GSN rules
    def _argument_view(self, principal, body, query, project_id):
        self._node(project_id)
        return {"project_id": int(project_id), "elements": [
            {"id": f"N{node['id']}", "node_id": node["id"], "type": "Goal",
             "statement": node.get("goal_statement") or node["title"]} for node in self.nodes.values()],
                "links": self.links.get(int(project_id), [])}

    def _link(self, project_id, body, add):
        links = self.links.setdefault(self._node(project_id)["id"], [])
        link = {"relationship": body["relationship"], "source": body["source"], "target": body["target"]}
        if add:
            links.append(link)
            return link
        if link not in links:
            raise _Status(404, "no such link")
        links.remove(link)
        return {"removed": True}

    # ---- content reviews (05-spec-citation-enforcement-and-review.md; no permission checks in the fake)
    def _list_reviews(self, principal, body, query):
        return [r for r in self.reviews.values()
                if r["project_id"] == int(query["project_id"])
                and query.get("status") in (None, r["status"])
                and (query.get("node_id") is None or r["node_id"] == int(query["node_id"]))]

    def _take_review(self, principal, body, query):
        pending = sorted((r for r in self.reviews.values()
                          if r["project_id"] == int(body["project_id"]) and r["status"] == "pending"),
                         key=lambda r: r["created_at"])
        if not pending:
            return NO_CONTENT
        record = pending[0]
        record.update(status="taken", reviewer=principal.get("agent_id"), taken_at="2026-11-25T01:00:00+00:00")
        return self.review_packets[record["id"]]

    def _held(self, principal, review_id) -> dict:
        record = self.reviews[review_id]
        if record["status"] != "taken" or record["reviewer"] != principal.get("agent_id"):
            raise _Status(409, "not the holder of a taken review")
        return record

    def _submit_verdict(self, principal, body, query, review_id):
        record = self._held(principal, review_id)
        record.update(status="passed" if body["passed"] else "failed", reason=body["reason"],
                      suggested_title=body.get("suggested_title"), findings=list(body.get("findings") or []),
                      reviewed_with=body.get("reviewed_with"), decided_at="2026-11-25T02:00:00+00:00")
        return record

    def _release_review(self, principal, body, query, review_id):
        record = self._held(principal, review_id)
        record.update(status="pending", reviewer=None, taken_at=None)
        return record

    def _override_review(self, principal, body, query, review_id):
        if principal["role"] != "admin":
            raise _Status(403, "admin only")
        record = self.reviews[review_id]
        if record["status"] != "failed":
            raise _Status(409, "only a failed review can be overridden")
        if not str(body.get("note", "")).strip():
            raise _Status(422, "an override needs a note")
        record.update(status="overridden", override_note=body["note"].strip(),
                      overridden_at="2026-11-25T03:00:00+00:00")
        return record


NO_CONTENT = object()


def _without_none(body: dict) -> dict:
    return {key: value for key, value in body.items() if value is not None}


class _Status(Exception):
    def __init__(self, code: int, detail: str):
        self.code, self.detail = code, detail


# --------------------------------------------------------------------------- fake client

class FakePlanningApiClient(PlanningApiClientInterface):
    """Minimal working client over any httpx transport (the fake server's MockTransport in tests)."""

    def __init__(self, settings: ClientSettings, transport: Optional[httpx.BaseTransport] = None):
        self._settings = settings
        self._transport = transport

    def with_token(self, token):
        return FakePlanningApiClient(ClientSettings(self._settings.base_url, self._settings.ca_cert_path,
                                                    token, self._settings.timeout_seconds), self._transport)

    @property
    def tls_verify(self) -> Union[str, bool]:
        if self._settings.ca_cert_path is not None:
            return str(self._settings.ca_cert_path)
        return urlparse(self._settings.base_url).hostname not in ("127.0.0.1", "localhost", "::1")

    def _call(self, method: str, path: str, json: Any = None, params: Optional[dict] = None) -> Any:
        headers = {"Authorization": f"Bearer {self._settings.token}"} if self._settings.token else {}
        try:
            with httpx.Client(base_url=self._settings.base_url, transport=self._transport,
                              verify=self.tls_verify, timeout=self._settings.timeout_seconds) as client:
                clean_params = {k: v for k, v in (params or {}).items() if v is not None}
                body: dict = {"json": json}
                if path in CAPTURE_PATHS:              # the signed capture request format, as the real client
                    content = jsonlib.dumps(json).encode("utf-8")
                    headers.update({"Content-Type": "application/json",
                                    **sign_capture_request(self._settings.token or "", method, path, content)})
                    body = {"content": content}
                response = client.request(method, path, params=clean_params, headers=headers, **body)
        except httpx.TransportError as error:
            raise ServerUnreachable(f"{type(error).__name__}: {error}") from error
        try:
            body = response.json()
        except ValueError:
            body = response.text
        if response.is_success:
            return body
        detail = body.get("detail", body) if isinstance(body, dict) else body
        error_type = {404: NotFound, 403: Forbidden, 409: Conflict, 422: Invalid, 423: Halted}.get(response.status_code)
        if error_type is not None:
            raise error_type(str(detail))
        raise ApiError(response.status_code, body)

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

    def create_project(self, title, context_summary):
        return self._call("POST", "/projects", {"title": title, "context_summary": context_summary})

    def create_node(self, parent_id, title, level_label, context_summary, labels=(), depends_on=None,
                    position=None, goal_statement=""):
        return self._call("POST", "/nodes", {
            "parent_id": parent_id, "title": title, "level_label": level_label,
            "context_summary": context_summary, "labels": list(labels),
            "depends_on": None if depends_on is None else list(depends_on), "position": position,
            "goal_statement": goal_statement})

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
            {"kind": kind, "title": title, "context_summary": context_summary, "goal_statement": goal_statement,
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
        return self._call("POST", "/reader/search", {"terms": terms, "ids": list(ids), **opts})

    def reader_json(self, reader_id, flags):
        return self._call("POST", f"/reader/{reader_id}/json", {"flags": list(flags)})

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

    def list_reviews(self, project_id, status=None, node_id=None):
        return self._call("GET", "/reviews", params={"project_id": project_id, "status": status, "node_id": node_id})

    def get_review(self, review_id):
        return self._call("GET", f"/reviews/{review_id}")

    def take_review(self, project_id):
        return self._call("POST", "/reviews/take", {"project_id": project_id}) or None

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

    def halt_server(self, project_id=None, reason=""):
        return self._call("POST", "/admin/halt", {"project_id": project_id, "reason": reason})

    def unhalt_server(self, project_id=None):
        return self._call("POST", "/admin/unhalt", {"project_id": project_id})

    def halt_status(self):
        return self._call("GET", "/admin/halt")

    def guidance(self, role, node_id=None):
        return self._call("GET", f"/guidance/{role}", params=None if node_id is None else {"node_id": node_id})

    def preset_choice(self, node_id, role="worker"):
        return self._call("GET", f"/guidance/{role}/preset", params={"node_id": node_id})

    def guidance_templates(self):
        return self._call("GET", "/guidance/templates")

    def guidance_rules(self):
        return self._call("GET", "/guidance/rules")


# --------------------------------------------------------------------------- recording client

def _recorder(name: str, signature: inspect.Signature) -> Callable:
    def method(self, *args, **kwargs):
        bound = signature.bind(self, *args, **kwargs)
        bound.apply_defaults()
        arguments = dict(bound.arguments)
        arguments.pop("self")
        for var_kw in [p.name for p in signature.parameters.values() if p.kind is p.VAR_KEYWORD]:
            arguments.update(arguments.pop(var_kw, {}))
        self.calls.append((name, arguments))
        if self.raise_error is not None:
            raise self.raise_error
        return self.responses.get(name, {"called": name})
    method.__name__ = name
    return method


def _build_recording_client() -> type:
    namespace: dict = {}
    for name, member in vars(PlanningApiClientInterface).items():
        if getattr(member, "__isabstractmethod__", False) and callable(member):
            namespace[name] = _recorder(name, inspect.signature(member))

    def __init__(self, settings: Optional[ClientSettings] = None, raise_error: Optional[Exception] = None,
                 responses: Optional[dict] = None):
        self.settings = settings or ClientSettings()
        self.calls: list = []
        self.raise_error = raise_error
        self.responses = dict(responses or {})

    namespace["__init__"] = __init__
    namespace["with_token"] = lambda self, token: self
    namespace["tls_verify"] = property(lambda self: True)
    namespace["__doc__"] = "Records (method, arguments) for every call; returns {'called': name}."
    return type("RecordingPlanningApiClient", (PlanningApiClientInterface,), namespace)


RecordingPlanningApiClient = _build_recording_client()
