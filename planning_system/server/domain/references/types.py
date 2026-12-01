"""reference_types: Reference (one fixed item), Citation (reference id + line range), temp cache entry."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping, Optional

ReferenceId = str
CacheId = str
AgentId = str
NodeId = int

ORIGIN_USER_EXCHANGE = "user_exchange"
ORIGIN_PROPOSAL_RESPONSE = "proposal_response"
ORIGIN_NODE = "node"
ORIGIN_DOCUMENT = "document"            # anything the reader loaded and an agent cited
ORIGIN_KNOWLEDGE_BASE = "knowledge_base"

# System-captured evidence (roadmap step 11, build log #153; user: "New origin per kind"). Only the local client
# stores these, as copies; every key below is always present in the reference's metadata (string values).
ORIGIN_COMMIT = "commit"
ORIGIN_REPO_FILE = "repo_file"
ORIGIN_COMMAND_RUN = "command_run"
ORIGIN_AGENT_TEXT = "agent_text"     # an agent's own words: backs only "agent W said X" (user: "Only 'agent said X'")
CAPTURED_EVIDENCE_FIELDS: Mapping[str, tuple[str, ...]] = {
    ORIGIN_COMMIT: ("sha", "branch", "message", "changed_files", "author_agent", "time"),
    ORIGIN_REPO_FILE: ("repo", "commit", "path", "lines", "blob_hash"),
    ORIGIN_COMMAND_RUN: ("command", "cwd", "commit", "dirty", "exit_code", "output_sha256", "run_by", "started_at",
                         "ended_at"),
    ORIGIN_AGENT_TEXT: ("agent_id", "role", "node_id", "time", "verbatim"),
}


@dataclass(frozen=True)
class Reference:
    id: ReferenceId
    origin: str
    text: str
    sha256: str
    metadata: Mapping[str, str] = field(default_factory=dict)
    owner: Optional[AgentId] = None
    superseded_by: Optional[ReferenceId] = None

    def said_at(self) -> datetime:
        """A user quote (user_exchange / proposal_response): when the user said it, from its `captured_at`
        metadata (ISO 8601). Said-time order decides which of two contradicting quotes supersedes the other
        (build log #100, #168)."""
        return datetime.fromisoformat(self.metadata[META_CAPTURED_AT])


META_CAPTURED_AT = "captured_at"     # user quotes: when the user said it (ISO 8601, from the client's capture time)


@dataclass(frozen=True)
class Citation:
    reference_id: ReferenceId
    start_line: int                  # 1-based, inclusive
    end_line: int                    # 1-based, inclusive


@dataclass(frozen=True)
class TempCacheEntry:
    """One item in an agent's temp cache (visible to that agent + admin; wiped freely)."""
    cache_id: CacheId
    owner: AgentId
    text: str
    sha256: str
    created_at: datetime
    metadata: Mapping[str, str] = field(default_factory=dict)
