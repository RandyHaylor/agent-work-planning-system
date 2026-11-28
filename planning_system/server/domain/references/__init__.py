"""references: ReferenceLibrary, temp cache, citations (spec: planning/05-spec-references-and-reader.md).

Public surface: import from this package, not its files. `fakes` stays a separate
test-support submodule. Nested children: `citation_syntax` (pure citation text form; other
domain packages and http_api depend on it alone), `reader` (all fastReader/quick-json-reader coupling),
`temp_cache`, `ingestion` (with the SourceFetcher port) and `library` (the ReferenceLibrary service).
Shared at this level: `interface`, `ports`, `types`, `line_range_mapping`."""
from .citation_syntax import citations_in, cites, format_citation, parse_citation, slice_lines
from .ingestion import (FetchFailed, Ingestion, SourceFetcher, SourceRequest, UploadRequest, UrlRequest,
    WebSearchRequest, user_exchange_text, user_message_lines)
from .interface import Reader, ReferenceLibrary, TempCache
from .library import ReferenceLibraryService
from .line_range_mapping import map_line_range
from .ports import Clock, ReferenceStoragePort, TempCacheStoragePort
from .reader import ReaderService, numbered
from .related import ReferenceSummary, RelatedFound, RelatedReferenceFinder, RelatedReferences
from .supersede import (CANDIDATE_STATUSES, FOUND_PROPOSED, FOUND_QUOTE_CHECK, FOUND_SAME_SOURCE, KIND_DOCUMENT,
    KIND_USER_QUOTE, SupersedeCandidate, SupersedeCandidateRegistry, SupersedeCandidateStoragePort,
    SupersedeCandidates)
from .temp_cache import TempCacheLifecycle
from .types import (AgentId, CacheId, Citation, NodeId, ORIGIN_DOCUMENT, ORIGIN_KNOWLEDGE_BASE, ORIGIN_NODE,
    ORIGIN_PROPOSAL_RESPONSE, ORIGIN_USER_EXCHANGE, Reference, ReferenceId, TempCacheEntry)

__all__ = ["CANDIDATE_STATUSES", "FOUND_PROPOSED", "FOUND_QUOTE_CHECK", "FOUND_SAME_SOURCE", "KIND_DOCUMENT",
           "KIND_USER_QUOTE", "SupersedeCandidate", "SupersedeCandidateRegistry", "SupersedeCandidateStoragePort",
           "SupersedeCandidates",
           "AgentId", "CacheId","Citation", "Clock", "FetchFailed", "Ingestion", "NodeId",
           "ORIGIN_DOCUMENT", "ORIGIN_KNOWLEDGE_BASE", "ORIGIN_NODE", "ORIGIN_PROPOSAL_RESPONSE",
           "ORIGIN_USER_EXCHANGE", "Reader", "ReaderService", "Reference", "ReferenceId", "ReferenceLibrary",
           "ReferenceLibraryService", "ReferenceStoragePort", "ReferenceSummary", "RelatedFound",
           "RelatedReferenceFinder", "RelatedReferences", "SourceFetcher", "SourceRequest", "TempCache",
           "TempCacheEntry", "TempCacheLifecycle", "TempCacheStoragePort", "UploadRequest", "UrlRequest",
           "WebSearchRequest", "citations_in", "cites", "format_citation", "map_line_range", "numbered",
           "parse_citation", "slice_lines", "user_exchange_text", "user_message_lines"]
