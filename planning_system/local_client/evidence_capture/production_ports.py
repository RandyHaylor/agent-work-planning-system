"""The real ports: the server through api_client (quote key for storing, the session's own token for GET /me) and the
agent sessions this client started (running-sessions registry + the harness adapter's session log)."""
from __future__ import annotations

from planning_system.api_client import PlanningApiClientInterface
from planning_system.errors import NotFound

from .ports import AgentSessionsPort, CapturingAgentPort, EvidenceServerPort
from .types import AgentSession, CapturedEvidence


class ApiEvidenceServer(EvidenceServerPort):
    def __init__(self, api: PlanningApiClientInterface, quote_key):
        """quote_key: quote_capture's ClientCredentialsPort (raises Forbidden when the install has none)."""
        self._api, self._quote_key = api, quote_key

    def store(self, evidence: CapturedEvidence) -> dict:
        return self._api.with_token(self._quote_key.quote_key()).store_captured_evidence(
            evidence.origin, evidence.text, dict(evidence.metadata), evidence.owner)


class ApiCapturingAgent(CapturingAgentPort):
    def __init__(self, api: PlanningApiClientInterface):
        self._api = api

    def agent_id(self) -> str:
        me = self._api.me()
        return str(me.get("agent_id") or me.get("role") or "unknown")


class RegistryAgentSessions(AgentSessionsPort):
    """registry: task_runner's RunningSessionsRegistry; adapter: the harness adapter (session_messages)."""

    def __init__(self, registry, adapter):
        self._registry, self._adapter = registry, adapter

    def session(self, agent_id: str) -> AgentSession:
        try:
            row = self._registry.get(agent_id)
        except KeyError:
            raise NotFound(f"this client started no session for agent {agent_id!r}") from None
        return AgentSession(agent_id, row.role, row.node_id, tuple(self._adapter.session_messages(agent_id)))
