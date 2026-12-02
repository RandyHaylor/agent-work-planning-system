"""Knowledge bases (roadmap step 12; user: "Restore the rule + build KBs"): separate from projects, exposed to projects,
a nested wiki of pages (title, one-line summary, text in the reference library), read by table of contents and drill
down. Run over the in-memory store and the Postgres store."""
import pytest

from planning_system.contract import Invalid, NotFound
from planning_system.server.domain.knowledge_base import KnowledgeBaseService
from planning_system.server.domain.knowledge_base.fakes import InMemoryKnowledgeBaseStore
from planning_system.server.domain.project_tree.fakes import TickingClock
from planning_system.server.domain.references import ORIGIN_KNOWLEDGE_BASE
from planning_system.server.domain.references.fakes import FakeReferenceLibrary, InMemoryReferenceStorage


@pytest.fixture(params=["fake", "real"])
def service(request):
    references = FakeReferenceLibrary(InMemoryReferenceStorage())
    if request.param == "fake":
        return KnowledgeBaseService(InMemoryKnowledgeBaseStore(), references, TickingClock())
    from planning_system.server.storage.postgres_knowledge_base_store import PostgresKnowledgeBaseStore
    from planning_system.server.storage.postgres_reference_store import PostgresReferenceStore
    from planning_system.server.domain.references import Ingestion, ReferenceLibraryService
    connection = request.getfixturevalue("connection")
    store = PostgresReferenceStore(connection)
    return KnowledgeBaseService(PostgresKnowledgeBaseStore(connection),
                                ReferenceLibraryService(store, Ingestion(store)), TickingClock())


@pytest.fixture
def projects(request):
    """Project ids the exposures point at (real nodes in Postgres)."""
    return 1, 2


def test_a_new_kb_is_exposed_to_no_project_until_the_admin_exposes_it(service, projects):
    kb = service.create("Maze game", "What we learned building maze games.")
    assert (kb.title, kb.summary, kb.exposed_project_ids) == ("Maze game", "What we learned building maze games.",
                                                              frozenset())
    service.set_exposed(kb.id, projects[0], True)
    assert service.get(kb.id).exposed_project_ids == frozenset({projects[0]})
    assert [k.id for k in service.exposed_to(projects[0])] == [kb.id]
    assert service.exposed_to(projects[1]) == []
    service.set_exposed(kb.id, projects[0], False)
    assert service.get(kb.id).exposed_project_ids == frozenset()
    assert [k.id for k in service.list()] == [kb.id]
    with pytest.raises(NotFound):
        service.get(999)


def test_pages_nest_and_the_toc_shows_titles_and_summaries_only(service):
    kb = service.create("Maze game", "Lessons.")
    top = service.write_page(kb.id, "Rendering", "How the maze is drawn.", "Use a canvas.\nRedraw per move.")
    child = service.write_page(kb.id, "Walls", "Wall thickness and colour.", "Walls are 2px, blue.", parent_id=top.id)
    toc = service.toc(kb.id)
    assert toc.knowledge_base.id == kb.id
    assert [(e.page.title, e.page.summary, [c.page.title for c in e.children]) for e in toc.entries] == \
        [("Rendering", "How the maze is drawn.", ["Walls"])]
    view = service.page(kb.id, child.id)
    assert view.text == "# Walls\n\nWall thickness and colour.\n\nWalls are 2px, blue.\n"
    assert view.reference.origin == ORIGIN_KNOWLEDGE_BASE and view.reference.metadata["kb_id"] == str(kb.id)
    assert service.page_reference_ids(kb.id) == [top.reference_id, child.reference_id]


def test_rewriting_a_page_supersedes_its_old_text(service):
    kb = service.create("Maze game", "Lessons.")
    page = service.write_page(kb.id, "Walls", "Wall colour.", "Blue.")
    again = service.write_page(kb.id, "Walls", "Wall colour.", "Red now.", page_id=page.id)
    assert again.id == page.id and again.reference_id != page.reference_id
    assert service.page(kb.id, page.id).text.endswith("Red now.\n")
    assert len(service.toc(kb.id).entries) == 1


def test_bad_pages_are_refused(service):
    kb = service.create("Maze game", "Lessons.")
    other = service.create("Other", "x.")
    page = service.write_page(other.id, "Elsewhere", "Another KB.", "x")
    with pytest.raises(Invalid):
        service.write_page(kb.id, "Walls", "two\nlines", "x")
    with pytest.raises(Invalid):
        service.write_page(kb.id, " ", "s", "x")
    with pytest.raises(NotFound):
        service.write_page(kb.id, "Walls", "s", "x", parent_id=page.id)        # a page of another KB
    with pytest.raises(NotFound):
        service.page(kb.id, page.id)
    with pytest.raises(Invalid):
        service.create("", "s")


def test_a_worker_sees_its_nodes_whitelist_or_else_the_projects_worker_defaults(service, projects):
    """Roadmap step 13 item 2. User: "ensuring that the planner has the responsibility of setting default exposed (to
    workers) kbs in a project, and can specify a custom white list on a node so workers see only the kb's explicitly
    listed (can be default plus more or a mix of default and non default)"."""
    project, node, other_node = projects[0], 50, 51
    a, b, c = (service.create(t, "s.") for t in ("A", "B", "C"))
    service.set_exposed(c.id, project, True)
    assert service.for_worker(project, node) == []             # the admin's exposure alone shows workers nothing
    assert service.set_worker_default(a.id, project, True).worker_default_project_ids == frozenset({project})
    assert [k.id for k in service.for_worker(project, node)] == [a.id]
    assert [k.id for k in service.for_worker(projects[1], node)] == []
    assert [k.id for k in service.set_node_whitelist(node, [b.id, a.id])] == [a.id, b.id]
    assert [k.id for k in service.node_whitelist(node)] == [a.id, b.id]
    assert service.get(b.id).whitelist_node_ids == frozenset({node})
    assert [k.id for k in service.for_worker(project, node)] == [a.id, b.id]
    service.set_node_whitelist(node, [b.id])                    # replaces: a default left out is not seen
    assert [k.id for k in service.for_worker(project, node)] == [b.id]
    assert [k.id for k in service.for_worker(project, other_node)] == [a.id]
    assert [k.id for k in service.for_planner(project, other_node)] == [a.id, c.id]
    assert [k.id for k in service.for_planner(project, node)] == [a.id, b.id, c.id]
    service.set_node_whitelist(node, [])                        # cleared: back to the defaults
    assert service.node_whitelist(node) == [] and [k.id for k in service.for_worker(project, node)] == [a.id]
    service.set_worker_default(a.id, project, False)
    assert service.for_worker(project, node) == []
    with pytest.raises(NotFound):
        service.set_node_whitelist(node, [999])
    with pytest.raises(NotFound):
        service.set_worker_default(999, project, True)
