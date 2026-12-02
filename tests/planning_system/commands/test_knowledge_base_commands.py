"""Knowledge bases through the commands (roadmap step 12; user: "Restore the rule + build KBs", "Planner, admin can
too"): the admin creates and exposes; a worker reads a KB exposed to its project by table of contents and drill down,
and proposes on its own node; the project's planner merges or rejects. Run with the fake and the real authorizer."""
import pytest

from planning_system.contract import Forbidden, Invalid, Principal
from planning_system.server import commands as C
from planning_system.server.commands.command_runner import CommandRunner
from planning_system.server.commands.fakes import FakeRequestAuthorizer, FixedServicesFactory, fake_services
from planning_system.server.commands.request_authorizer import RequestAuthorizer
from planning_system.server.storage.fakes import InMemoryStorage

ADMIN = Principal(None, "admin")


@pytest.fixture(params=["fake", "real"])
def world(request):
    storage = InMemoryStorage()
    s = fake_services(storage.stores)
    authorizer = FakeRequestAuthorizer() if request.param == "fake" else RequestAuthorizer()
    run = CommandRunner(storage.transactions, storage.stores_for, FixedServicesFactory(s), authorizer).run
    project = s.tree.create(None, "P", "what we're doing", "p")
    task = s.tree.create(project.id, "T", "build", "t")
    other = s.tree.create(None, "Q", "what we're doing", "q")
    other_task = s.tree.create(other.id, "U", "build", "u")
    return dict(run=run, s=s, project=project, task=task,
                planner=Principal("pl", "planner", project.id, project.id),
                worker=Principal("wk", "worker", project.id, task.id),
                other_planner=Principal("pq", "planner", other.id, other.id),
                other_worker=Principal("wq", "worker", other.id, other_task.id))


def _kb(world, exposed=True):
    run = world["run"]
    kb = run(C.CreateKnowledgeBase("Maze game", "What we learned building maze games."), ADMIN)
    if exposed:
        run(C.SetKnowledgeBaseExposure(kb.id, world["project"].id), ADMIN)
    return kb


def test_only_the_admin_creates_and_exposes_and_only_to_a_project(world):
    run = world["run"]
    with pytest.raises(Forbidden):
        run(C.CreateKnowledgeBase("x", "y"), world["planner"])
    kb = _kb(world, exposed=False)
    with pytest.raises(Forbidden):
        run(C.SetKnowledgeBaseExposure(kb.id, world["project"].id), world["planner"])
    with pytest.raises(Invalid):
        run(C.SetKnowledgeBaseExposure(kb.id, world["task"].id), ADMIN)
    assert run(C.SetKnowledgeBaseExposure(kb.id, world["project"].id), ADMIN).exposed_project_ids == \
        frozenset({world["project"].id})


def test_a_worker_reads_only_a_kb_exposed_to_its_project_by_toc_page_search_and_the_reader(world):
    run = world["run"]
    kb = _kb(world)
    page = run(C.WriteKnowledgeBasePage(kb.id, "Walls", "Wall thickness and colour.", "Walls are 2px, blue."),
               ADMIN)
    assert [k.id for k in run(C.ListKnowledgeBases(), world["worker"])] == [kb.id]
    assert run(C.ListKnowledgeBases(), world["other_worker"]) == []
    toc = run(C.GetKnowledgeBaseToc(kb.id), world["worker"])
    assert [(e.page.title, e.page.summary) for e in toc.entries] == [("Walls", "Wall thickness and colour.")]
    assert run(C.GetKnowledgeBasePage(kb.id, page.id), world["worker"])["text"].endswith("Walls are 2px, blue.\n")
    found = run(C.SearchKnowledgeBase(kb.id, "blue"), world["worker"])
    assert found["pages"][0]["reference_id"] == page.reference_id and found["results"]
    assert "blue" in run(C.ReaderLines(page.reference_id, 5, 5), world["worker"])["text"]
    for command in (C.GetKnowledgeBaseToc(kb.id), C.ReaderLines(page.reference_id, 1, 1)):
        with pytest.raises(Forbidden):
            run(command, world["other_worker"])


def test_pages_are_written_by_the_admin_or_the_planner_of_an_exposed_project(world):
    run = world["run"]
    kb = _kb(world)
    run(C.WriteKnowledgeBasePage(kb.id, "Rendering", "How the maze is drawn.", "Canvas."), world["planner"])
    for who in ("worker", "other_planner"):
        with pytest.raises(Forbidden):
            run(C.WriteKnowledgeBasePage(kb.id, "x", "y", "z"), world[who])


def test_a_worker_proposes_on_its_own_node_and_the_planner_merges_it_into_a_page(world):
    run, s = world["run"], world["s"]
    kb = _kb(world)
    stored = run(C.ProposeKnowledgeBaseEntry(kb.id, world["task"].id, "Walls", "Wall colour.", "Walls are blue."),
                 world["worker"])
    proposals = run(C.ListKnowledgeBaseProposals(world["project"].id), world["planner"])
    assert [(p.node_id, p.kb_id, p.title, p.summary, p.body) for p in proposals] == \
        [(world["task"].id, kb.id, "Walls", "Wall colour.", "Walls are blue.")]
    with pytest.raises(Forbidden):
        run(C.MergeKnowledgeBaseProposal(world["task"].id, proposals[0].item), world["other_planner"])
    merged = run(C.MergeKnowledgeBaseProposal(world["task"].id, proposals[0].item), world["planner"])
    assert merged["status"] == "resolved"
    assert [e.page.title for e in s.knowledge_bases.toc(kb.id).entries] == ["Walls"]
    assert run(C.ListKnowledgeBaseProposals(world["project"].id), world["planner"]) == []
    closed = [c for c in s.tree.content(world["task"].id) if c.item == proposals[0].item][0]
    assert closed.status == "resolved" and stored is not None


def test_the_reply_to_a_proposal_says_the_planner_or_admin_reviews_and_merges_it_into_the_kb(world):
    """Roadmap step 13 item 1: not "turns it into GSN elements"."""
    stored = world["run"](C.ProposeKnowledgeBaseEntry(_kb(world).id, world["task"].id, "Walls", "Wall colour.",
                                                      "Walls are blue."), world["worker"])
    assert "GSN" not in stored.message
    assert "reviews it and merges it into the knowledge base" in stored.message
    for command in ("planning kb proposals", "planning kb merge", "planning kb reject"):
        assert command in stored.message


def test_a_proposal_naming_a_page_replaces_it_and_a_rejected_one_is_withdrawn(world):
    run, s = world["run"], world["s"]
    kb = _kb(world)
    page = run(C.WriteKnowledgeBasePage(kb.id, "Walls", "Wall colour.", "Blue."), ADMIN)
    run(C.ProposeKnowledgeBaseEntry(kb.id, world["task"].id, "Walls", "Wall colour.", "Red now.", page.id),
        world["worker"])
    run(C.ProposeKnowledgeBaseEntry(kb.id, world["task"].id, "Scratch", "Temporary note.", "Not durable."),
        world["worker"])
    first, second = run(C.ListKnowledgeBaseProposals(world["project"].id), world["planner"])
    assert first.page_id == page.id
    run(C.MergeKnowledgeBaseProposal(world["task"].id, first.item), world["planner"])
    assert s.knowledge_bases.page(kb.id, page.id).text.endswith("Red now.\n")
    assert len(s.knowledge_bases.toc(kb.id).entries) == 1
    assert run(C.RejectKnowledgeBaseProposal(world["task"].id, second.item, "transient: belongs on a node"),
               world["planner"])["status"] == "withdrawn"
    assert run(C.ListKnowledgeBaseProposals(world["project"].id), world["planner"]) == []


def test_proposals_only_from_workers_and_only_for_a_kb_exposed_to_their_project(world):
    run = world["run"]
    kb = _kb(world, exposed=False)
    with pytest.raises(Forbidden):
        run(C.ProposeKnowledgeBaseEntry(kb.id, world["task"].id, "Walls", "Wall colour.", "Blue."), world["worker"])
    with pytest.raises(Invalid):
        run(C.ProposeKnowledgeBaseEntry(kb.id, world["task"].id, "Walls", "Wall colour.", "Blue."),
            world["planner"])


def test_briefs_name_the_exposed_kbs_only_never_their_pages(world):
    """Concept: a broad table of contents and brief summary, "never dumped into context"."""
    run = world["run"]
    assert "KNOWLEDGE BASES" not in run(C.GetSessionBrief(world["task"].id, "worker"), world["worker"]).text
    kb = _kb(world)
    run(C.WriteKnowledgeBasePage(kb.id, "Walls", "Wall colour.", "SECRET PAGE BODY"), ADMIN)
    worker = run(C.GetSessionBrief(world["task"].id, "worker"), world["worker"]).text
    planner = run(C.GetSessionBrief(world["project"].id, "planner"), world["planner"]).text
    for text in (worker, planner):
        assert f'KB {kb.id} "Maze game": What we learned building maze games.' in text
        assert "planning kb toc" in text and "SECRET PAGE BODY" not in text and "Walls" not in text
    assert f"planning kb propose <kb> --node {world['task'].id}" in worker and "planning kb merge" in planner
