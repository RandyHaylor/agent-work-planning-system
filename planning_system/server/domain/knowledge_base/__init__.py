"""knowledge_base: knowledge bases, separate from projects and exposed to them, each a nested wiki of pages whose text
is in the reference library (roadmap step 12; spec planning/05-spec-gap-check-resume-kb.md section 3).

Public surface: import from this package, not its files. `fakes` stays a separate test-support submodule."""
from .interface import KnowledgeBases
from .knowledge_base_service import KnowledgeBaseService, page_text
from .ports import KnowledgeBaseStoragePort
from .types import KnowledgeBase, Page, PageView, Toc, TocEntry

__all__ = ["KnowledgeBase", "KnowledgeBaseService", "KnowledgeBaseStoragePort", "KnowledgeBases", "Page", "PageView",
           "Toc", "TocEntry", "page_text"]
