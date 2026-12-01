"""services: Services, the domain facades (interfaces only) built over the Stores of one transaction,
and the ServicesFactory port. The real factory (DomainServicesFactory) is composition and lives in
planning_system/server/domain_wiring.py."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from assurance_case import ReferenceProvider
from planning_system.server.domain.access import PermissionPolicy
from planning_system.server.domain.node_argument import NodeArgument
from planning_system.server.domain.case_verification import CaseVerification
from planning_system.server.domain.agent_registry import AgentRegistry
from planning_system.server.domain.authentication import AdminSessions, CredentialIssuer
from planning_system.server.domain.citation_enforcement import CitationEnforcement
from planning_system.server.domain.content_review import ReviewLedger
from planning_system.server.domain.context_assembly import ContextAssembler
from planning_system.server.domain.knowledge_base import KnowledgeBases
from planning_system.server.domain.project_tree import ProjectTree
from planning_system.server.domain.references import Reader, ReferenceLibrary, RelatedReferences, TempCache
from planning_system.server.domain.session_brief import SessionBriefs
from planning_system.server.domain.system_halt import HaltSwitch
from planning_system.server.domain.task_assignment import TaskAssigner
from planning_system.server.storage.storage import Stores


@dataclass(frozen=True)
class Services:
    tree: ProjectTree
    references: ReferenceLibrary
    temp_cache: TempCache
    context: ContextAssembler
    agents: AgentRegistry
    issuer: CredentialIssuer
    admin_sessions: AdminSessions
    policy: PermissionPolicy
    task_assigner: TaskAssigner
    enforcement: CitationEnforcement
    reviews: ReviewLedger
    reader: Optional[Reader] = None
    related: Optional[RelatedReferences] = None          # same-source / same-topic lookup ("search first")
    halt: Optional[HaltSwitch] = None                    # the admin's stop switch (build log #68)
    briefs: Optional[SessionBriefs] = None               # session start prompts (build log #72)
    argument: Optional[NodeArgument] = None              # the node tree as one GSN argument (build log #124)
    case_verification: Optional[CaseVerification] = None  # the reviewer-backed wrapper around it
    quotes: Optional[ReferenceProvider] = None            # reads an element's references with the quotes loaded
    knowledge_bases: Optional[KnowledgeBases] = None      # knowledge bases exposed to projects (roadmap step 12)


class ServicesFactory(ABC):
    @abstractmethod
    def __call__(self, stores: Stores) -> Services: ...
