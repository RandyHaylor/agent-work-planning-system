"""Storage: what the server composition gets. Stores: every store bound to one connection."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from planning_system.configuration import ConfigSection
from planning_system.server.domain.agent_registry import AgentRegistryStoragePort
from planning_system.server.domain.authentication import CredentialStoragePort
from planning_system.server.domain.case_quotes import ElementCitationStoragePort
from planning_system.server.domain.content_review import ReviewStoragePort
from planning_system.server.domain.knowledge_base import KnowledgeBaseStoragePort
from planning_system.server.domain.node_argument import ArgumentLinkStoragePort
from planning_system.server.domain.project_tree import TreeStoragePort
from planning_system.server.domain.references import ReferenceStoragePort, TempCacheStoragePort
from planning_system.server.domain.system_halt import HaltStoragePort

from alembic import command
from alembic.config import Config as AlembicConfig

from .engine_setup import Transactions, TransactionsInterface, create_engine_from_section
from .postgres_agent_registry_store import PostgresAgentRegistryStore
from .postgres_argument_link_store import PostgresArgumentLinkStore
from .postgres_credential_store import PostgresCredentialStore
from .postgres_element_citation_store import PostgresElementCitationStore
from .postgres_halt_store import PostgresHaltStore
from .postgres_knowledge_base_store import PostgresKnowledgeBaseStore
from .postgres_reference_store import PostgresReferenceStore
from .postgres_review_store import PostgresReviewStore
from .postgres_temp_cache_store import PostgresTempCacheStore
from .postgres_tree_store import PostgresTreeStore

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


@dataclass(frozen=True)
class Stores:
    tree: TreeStoragePort
    references: ReferenceStoragePort
    temp_cache: TempCacheStoragePort
    credentials: CredentialStoragePort
    agent_registry: AgentRegistryStoragePort
    reviews: ReviewStoragePort
    halts: Optional[HaltStoragePort] = None
    argument_links: Optional[ArgumentLinkStoragePort] = None              # hand-added GSN links (build log #124)
    element_citations: Optional[ElementCitationStoragePort] = None        # which element cites which quote (#120)
    knowledge_bases: Optional[KnowledgeBaseStoragePort] = None            # knowledge bases (roadmap step 12)


@dataclass(frozen=True)
class Storage:
    transactions: TransactionsInterface

    def stores_for(self, conn) -> Stores:
        return Stores(tree=PostgresTreeStore(conn), references=PostgresReferenceStore(conn),
                      temp_cache=PostgresTempCacheStore(conn), credentials=PostgresCredentialStore(conn),
                      agent_registry=PostgresAgentRegistryStore(conn), reviews=PostgresReviewStore(conn),
                      halts=PostgresHaltStore(conn), argument_links=PostgresArgumentLinkStore(conn),
                      element_citations=PostgresElementCitationStore(conn),
                      knowledge_bases=PostgresKnowledgeBaseStore(conn))


def create_storage(section: ConfigSection) -> Storage:
    """Engine from the section -> Transactions -> Storage."""
    return Storage(Transactions(create_engine_from_section(section)))


def run_migrations(section: ConfigSection) -> None:
    """alembic upgrade head on the section's dsn (script_location = MIGRATIONS_DIR); used by bootstrap."""
    config = AlembicConfig()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", section.get("dsn").replace("%", "%%"))
    command.upgrade(config, "head")
