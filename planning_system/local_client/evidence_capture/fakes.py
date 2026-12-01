"""Test support: in-memory ports for evidence_capture."""
from __future__ import annotations

from planning_system.errors import NotFound

from .ports import AgentSessionsPort, CapturingAgentPort, EvidenceServerPort
from .types import AgentSession, CapturedEvidence


class RecordingEvidenceServer(EvidenceServerPort):
    def __init__(self):
        self.stored: list[CapturedEvidence] = []

    def store(self, evidence):
        self.stored.append(evidence)
        reference_id = f"ref-{len(self.stored)}"
        lines = max(1, len(evidence.text.splitlines()))
        return {"reference_id": reference_id, "citation": f"[{reference_id}:1-{lines}]",
                "provenance": f"{evidence.origin} for {evidence.owner}"}


class FakeAgentSessions(AgentSessionsPort):
    def __init__(self, sessions: dict[str, AgentSession]):
        self._sessions = sessions

    def session(self, agent_id):
        if agent_id not in self._sessions:
            raise NotFound(agent_id)
        return self._sessions[agent_id]


class FakeCapturingAgent(CapturingAgentPort):
    def __init__(self, agent_id: str):
        self._agent_id = agent_id

    def agent_id(self):
        return self._agent_id
