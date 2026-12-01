"""System-captured evidence and provenance (roadmap step 11, build log #153; spec 05-spec-references-and-reader.md
section 5). User: "when something is cited it's added as a citation to the citation system not just trusted that
repo or agent comment will always be there"; provenance from origin + owner + metadata; "New origin per kind"."""
import pytest

from planning_system.contract import Invalid
from planning_system.server.domain.references import (CAPTURED_EVIDENCE_FIELDS, ORIGIN_AGENT_TEXT, ORIGIN_COMMAND_RUN,
                                                      ORIGIN_COMMIT, ORIGIN_REPO_FILE, Citation, Reference,
                                                      provenance_line)
from planning_system.server.domain.references.fakes import FakeReferenceLibrary, InMemoryReferenceStorage
from planning_system.server.domain.references.library.reference_library import ReferenceLibraryService

COMMIT = {"sha": "a1b2c3d4e5f6a7b8c9d0", "branch": "task/7-maze", "message": "Add maze generator",
          "changed_files": "src/maze.js,test/maze.test.js", "author_agent": "worker-7",
          "time": "2026-12-01T10:00:00+00:00"}
REPO_FILE = {"repo": "maze", "commit": "a1b2c3d4e5f6a7b8c9d0", "path": "src/maze.js", "lines": "10-20",
             "blob_hash": "f00dfeedf00dfeedf00d"}
COMMAND_RUN = {"command": "npm test", "cwd": "/w/repo", "commit": "a1b2c3d4e5f6a7b8c9d0", "dirty": "false",
               "exit_code": "0", "output_sha256": "abc", "run_by": "worker-7",
               "started_at": "2026-12-01T10:01:00+00:00", "ended_at": "2026-12-01T10:01:09+00:00"}
AGENT_TEXT = {"agent_id": "worker-7", "role": "worker", "node_id": "7", "time": "2026-12-01T10:02:00+00:00",
              "verbatim": "true"}
CASES = [(ORIGIN_COMMIT, COMMIT, "planner-1"), (ORIGIN_REPO_FILE, REPO_FILE, "planner-1"),
         (ORIGIN_COMMAND_RUN, COMMAND_RUN, "worker-7"), (ORIGIN_AGENT_TEXT, AGENT_TEXT, "worker-7")]


@pytest.fixture(params=["fake", "real"])
def library(request):
    storage = InMemoryReferenceStorage()
    return FakeReferenceLibrary(storage) if request.param == "fake" else ReferenceLibraryService(storage)


def test_the_four_origins_and_their_fields():
    assert set(CAPTURED_EVIDENCE_FIELDS) == {"commit", "repo_file", "command_run", "agent_text"}
    for origin, metadata, _ in CASES:
        assert set(CAPTURED_EVIDENCE_FIELDS[origin]) == set(metadata)


@pytest.mark.parametrize("origin, metadata, owner", CASES)
def test_captured_evidence_is_stored_as_a_copy_with_origin_owner_and_metadata(library, origin, metadata, owner):
    ref = library.store_captured_evidence(origin, "18 of 18 passing\nok", metadata, owner)
    stored = library.get(ref.id)
    assert (stored.origin, stored.text, dict(stored.metadata), stored.owner) == (
        origin, "18 of 18 passing\nok", metadata, owner)
    assert library.render(Citation(ref.id, 1, 1)) == "18 of 18 passing"


def test_each_capture_is_its_own_reference_even_with_the_same_text(library):
    """The same output at another commit is other evidence: no dedupe by content for captured evidence."""
    first = library.store_captured_evidence(ORIGIN_COMMAND_RUN, "ok", COMMAND_RUN, "worker-7")
    second = library.store_captured_evidence(ORIGIN_COMMAND_RUN, "ok", {**COMMAND_RUN, "commit": "ffff"}, "worker-7")
    assert first.id != second.id
    assert library.get(second.id).metadata["commit"] == "ffff"


@pytest.mark.parametrize("origin, metadata, problem", [
    ("document", {}, "not a captured"),
    (ORIGIN_COMMIT, {k: v for k, v in COMMIT.items() if k != "sha"}, "sha"),
    (ORIGIN_COMMIT, {**COMMIT, "extra": "x"}, "extra"),
])
def test_wrong_origin_or_fields_are_refused(library, origin, metadata, problem):
    with pytest.raises(Invalid, match=problem):
        library.store_captured_evidence(origin, "text", metadata, "worker-7")


def test_empty_text_is_refused(library):
    with pytest.raises(Invalid):
        library.store_captured_evidence(ORIGIN_COMMAND_RUN, "", COMMAND_RUN, "worker-7")


def _ref(origin, metadata, owner=None):
    return Reference("ref-x", origin, "text", "sha", metadata, owner)


@pytest.mark.parametrize("reference, expected", [
    (_ref(ORIGIN_COMMIT, COMMIT, "planner-1"),
     ["commit a1b2c3d4e5f6", "task/7-maze", "worker-7", "Add maze generator", "src/maze.js", "planner-1",
      "2026-12-01T10:00:00+00:00"]),
    (_ref(ORIGIN_REPO_FILE, REPO_FILE, "planner-1"),
     ["src/maze.js", "lines 10-20", "commit a1b2c3d4e5f6", "maze", "f00dfeedf00d", "planner-1"]),
    (_ref(ORIGIN_COMMAND_RUN, COMMAND_RUN, "worker-7"),
     ["`npm test`", "worker-7", "/w/repo", "commit a1b2c3d4e5f6", "exit code 0", "2026-12-01T10:01:00+00:00"]),
    (_ref(ORIGIN_AGENT_TEXT, AGENT_TEXT, "worker-7"),
     ["worker-7", "worker", "node 7", "word for word", "2026-12-01T10:02:00+00:00", "not evidence"]),
    (_ref("user_exchange", {"session_id": "s-1"}), ["user", "s-1"]),
    (_ref("proposal_response", {"node_id": "3"}), ["proposal", "node 3"]),
    (_ref("node", {"node_id": "4"}), ["node 4"]),
    (_ref("document", {"locator": "https://x.org/a", "content_type": "text/html", "strategy_used": "readability"},
          "worker-2"), ["https://x.org/a", "worker-2", "text/html"]),
    (_ref("knowledge_base", {"name": "kb"}, "a"), ["knowledge_base", "name=kb"]),
])
def test_provenance_line_for_every_origin(reference, expected):
    line = provenance_line(reference)
    assert "\n" not in line
    for part in expected:
        assert part in line, (part, line)


def test_dirty_working_tree_is_named():
    assert "uncommitted" in provenance_line(_ref(ORIGIN_COMMAND_RUN, {**COMMAND_RUN, "dirty": "true"}, "w"))
    assert "uncommitted" not in provenance_line(_ref(ORIGIN_COMMAND_RUN, COMMAND_RUN, "w"))


def test_every_resolved_citation_carries_its_provenance_line():
    """What the reviewer is sent (review packets) carries the line for every origin."""
    from planning_system.server.domain.content_review import resolve_citation
    refs = FakeReferenceLibrary()
    run = refs.store_captured_evidence(ORIGIN_COMMAND_RUN, "18 passing", COMMAND_RUN, "worker-7")
    exchange = refs.store_user_exchange("s-9", "yes", "Ship it?", "2026-11-30T17:00:01+00:00")
    assert resolve_citation(refs, Citation(run.id, 1, 1)).provenance == provenance_line(refs.get(run.id))
    assert "s-9" in resolve_citation(refs, Citation(exchange.id, 2, 2)).provenance
