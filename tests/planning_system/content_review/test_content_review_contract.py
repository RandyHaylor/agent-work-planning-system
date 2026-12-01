"""Contract tests for content_review (spec tests 9-10), run against [fake, real]. The real ledger runs
over the in-memory storage port here; the Postgres store's SKIP LOCKED take runs on a throwaway
database (two connections) in test_review_store_postgres.py."""
from datetime import timedelta

import pytest

from planning_system.contract import Conflict, Invalid, NotFound
from planning_system.server.domain.content_review import (CHANGES_FOUND, FAILED, OVERRIDDEN, PASSED, PENDING, SUPERSEDED, TAKEN,
                                                          JudgedSubject, ReviewLedgerService, ReviewSubject,
                                                          Verdict)
from planning_system.server.domain.references import citations_in
from planning_system.server.domain.content_review.fakes import (FakeReviewLedger, InMemoryReviewStorage,
                                                                TickingClock)
from planning_system.server.domain.project_tree.fakes import FakeProjectTree, InMemoryTreeStorage
from planning_system.server.domain.project_tree.fakes import TickingClock as TreeClock
from planning_system.server.domain.references.fakes import FakeReferenceLibrary, InMemoryReferenceStorage
from planning_system.server.domain.references.types import Reference


@pytest.fixture
def world():
    storage = InMemoryReferenceStorage()
    references = FakeReferenceLibrary(storage)
    tree = FakeProjectTree(InMemoryTreeStorage(), references, TreeClock())
    project = tree.create(None, "P", "what we're doing", "p")
    node = tree.create(project.id, "cache lifetime", "high-level plan", "How long entries live.")
    user = references.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:01+00:00")
    storage.save(Reference("ref-doc", "document", "a\nTTL is 72 hours\nc", "sha-doc"))
    content = tree.add_content(node.id, f"TTL is 72 hours [{user.id}:2-2] [ref-doc:2-2]", ("requirement",), "planner-1")
    return dict(references=references, tree=tree, project=project, node=node, user=user, content=content)


def subjects(world):
    """What the verification wrapper hands the ledger; here a record's key is the content item and its citations are
    inline (content_review never reads GSN itself)."""
    def subject(record):
        node = world["tree"].get(record.node_id)
        text = world["references"].get(record.content_reference_id, follow_superseded=False).text
        return ReviewSubject(node.title, node.context_summary, text, tuple(citations_in(text)), "G1", "Goal",
                             "supported by: Sn1", True)
    return subject


def project_citations(world):
    return lambda project_id: world["tree"].project_citations(project_id)


@pytest.fixture(params=["fake", "real"])
def make_ledger(request, world):
    def make(clock=None):
        clock = clock or TickingClock()
        if request.param == "fake":
            return FakeReviewLedger(world["references"], world["tree"], subjects(world), project_citations(world),
                                    clock, task_briefs=task_briefs)
        return ReviewLedgerService(InMemoryReviewStorage(), world["references"], world["tree"], clock,
                                   subjects(world), project_citations(world), task_briefs=task_briefs)
    return make


def task_briefs(node_id):
    return f"WORKER BRIEF of task {node_id}"


def open_one(ledger, world):
    return ledger.open_element(world["project"].id, world["node"].id, world["content"].reference_id, "v1",
                               JudgedSubject("TTL is 72 hours", ("ref-doc:2-2",)))


# 9
def test_9_open_is_pending_and_listed(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    assert record.status == PENDING and record.id.startswith("rev-") and record.reviewer is None
    assert (record.judged_statement, record.judged_references, record.verdict) == \
        ("TTL is 72 hours", ("ref-doc:2-2",), None)                    # what it judged, kept (#138)
    assert [r.id for r in ledger.list(world["project"].id, PENDING)] == [record.id]
    assert ledger.list(world["project"].id, FAILED) == []
    assert ledger.list(world["project"].id, node_id=world["node"].id)[0].id == record.id
    assert ledger.get(record.id) == record
    with pytest.raises(NotFound):
        ledger.get("rev-missing")


def test_9b_take_marks_taken_and_never_hands_out_the_same_record_twice(make_ledger, world):
    ledger = make_ledger()
    first, second = open_one(ledger, world), open_one(ledger, world)
    a = ledger.take_next(world["project"].id, "reviewer-a")
    b = ledger.take_next(world["project"].id, "reviewer-b")
    assert {a.review_id, b.review_id} == {first.id, second.id}
    assert a.review_id == first.id                              # oldest first
    assert ledger.take_next(world["project"].id, "reviewer-c") is None
    assert ledger.get(first.id).status == TAKEN and ledger.get(first.id).reviewer == "reviewer-a"


def test_9c_only_the_holder_submits_or_releases(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    with pytest.raises(Conflict):
        ledger.submit(record.id, "reviewer-a", Verdict(True, "ok"))        # not taken yet
    ledger.take_next(world["project"].id, "reviewer-a")
    with pytest.raises(Conflict):
        ledger.submit(record.id, "intruder", Verdict(True, "ok"))
    with pytest.raises(Conflict):
        ledger.release(record.id, "intruder")
    decided = ledger.submit(record.id, "reviewer-a", Verdict(False, "quote does not say 72", "cache lifetime"))
    assert (decided.status, decided.reason, decided.suggested_title) == (FAILED, "quote does not say 72",
                                                                         "cache lifetime")
    assert decided.decided_at is not None and decided.verdict == FAILED
    with pytest.raises(Conflict):
        ledger.submit(record.id, "reviewer-a", Verdict(True, "again"))


def test_9d_release_returns_to_pending(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    ledger.take_next(world["project"].id, "reviewer-a")
    ledger.release(record.id, "reviewer-a")
    assert ledger.get(record.id).status == PENDING and ledger.get(record.id).reviewer is None
    assert ledger.take_next(world["project"].id, "reviewer-b").review_id == record.id


def test_9e_lease_expiry_returns_a_taken_record_to_pending(make_ledger, world):
    clock = TickingClock()
    ledger = make_ledger(clock)
    record = open_one(ledger, world)
    ledger.take_next(world["project"].id, "reviewer-a")
    assert ledger.expire_leases(timedelta(minutes=10)) == 0
    clock.advance(timedelta(minutes=11))
    assert ledger.take_next(world["project"].id, "reviewer-b").review_id == record.id   # expired at take
    assert ledger.get(record.id).reviewer == "reviewer-b"


def test_9e2_a_crashed_reviewers_review_goes_back_to_its_restarted_loop(make_ledger, world):
    """Roadmap step 9 (build log #147): a reviewer crashed holding a review; its loop restarts under the same reviewer
    id. Before the lease passes the review stays taken; after it, the next take hands it out again."""
    clock = TickingClock()
    ledger = make_ledger(clock)
    record = open_one(ledger, world)
    ledger.take_next(world["project"].id, "reviewer-1")             # then the loop crashes
    assert ledger.take_next(world["project"].id, "reviewer-1") is None
    clock.advance(timedelta(minutes=11))
    assert ledger.take_next(world["project"].id, "reviewer-1").review_id == record.id


def test_9f_supersede_for_marks_the_elements_records_superseded(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    ledger.take_next(world["project"].id, "reviewer-a")
    ledger.submit(record.id, "reviewer-a", Verdict(False, "no"))
    pending = open_one(ledger, world)
    ledger.supersede_for(world["content"].reference_id)
    assert {ledger.get(record.id).status, ledger.get(pending.id).status} == {SUPERSEDED}
    assert (ledger.get(record.id).verdict, ledger.get(pending.id).verdict) == (FAILED, None)   # kept (#138)
    assert ledger.get(record.id).reason == "no"
    assert ledger.blocking_in_project(world["project"].id) == []


def test_blocking_in_project_is_only_that_projects_reviews(make_ledger, world):
    ledger = make_ledger()
    open_one(ledger, world)
    assert ledger.blocking_in_project(world["project"].id + 999) == []


def test_9g_blocking_in_project_is_pending_taken_and_failed(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    assert [r.id for r in ledger.blocking_in_project(world["project"].id)] == [record.id]
    ledger.take_next(world["project"].id, "a")
    assert len(ledger.blocking_in_project(world["project"].id)) == 1
    ledger.submit(record.id, "a", Verdict(False, "no"))
    assert len(ledger.blocking_in_project(world["project"].id)) == 1
    other = open_one(ledger, world)
    ledger.take_next(world["project"].id, "a")
    ledger.submit(other.id, "a", Verdict(True, "ok"))
    assert [r.id for r in ledger.blocking_in_project(world["project"].id)] == [record.id]
    assert ledger.get(other.id).status == PASSED


# admin override (roadmap step 4, build log #142)
def test_override_marks_a_failed_review_overridden_keeps_verdict_reason_and_note_and_stops_gating(make_ledger,
                                                                                                    world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    ledger.take_next(world["project"].id, "a")
    ledger.submit(record.id, "a", Verdict(False, "quote does not say 72"))
    overridden = ledger.override(record.id, "the user confirmed 72 hours by phone")
    assert overridden.status == OVERRIDDEN and overridden.verdict == FAILED
    assert overridden.reason == "quote does not say 72"
    assert overridden.override_note == "the user confirmed 72 hours by phone"
    assert overridden.overridden_at is not None
    assert ledger.get(record.id) == overridden
    assert ledger.blocking_in_project(world["project"].id) == []
    ledger.supersede_for(world["content"].reference_id)                # a later submit replaces it as usual
    assert ledger.get(record.id).status == SUPERSEDED
    assert ledger.get(record.id).override_note == "the user confirmed 72 hours by phone"


def test_override_only_of_a_failed_review_and_with_a_note(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    with pytest.raises(Conflict):
        ledger.override(record.id, "note")                            # pending
    ledger.take_next(world["project"].id, "a")
    ledger.submit(record.id, "a", Verdict(True, "ok"))
    with pytest.raises(Conflict):
        ledger.override(record.id, "note")                            # passed
    failed = open_one(ledger, world)
    ledger.take_next(world["project"].id, "a")
    ledger.submit(failed.id, "a", Verdict(False, "no"))
    with pytest.raises(Invalid):
        ledger.override(failed.id, "   ")
    ledger.override(failed.id, "ok by admin")
    with pytest.raises(Conflict):
        ledger.override(failed.id, "again")                           # already overridden
    with pytest.raises(NotFound):
        ledger.override("rev-missing", "note")


def test_a_quote_check_that_finds_changes_reads_changes_found_not_failed(make_ledger, world):
    """Roadmap step 6 (build log #144): "Quote-check status reads "changes found", not "failed"." """
    ledger = make_ledger()
    check = ledger.open_quote_check(world["project"].id, world["node"].id, world["content"].reference_id, "ref-new")
    ledger.take_next(world["project"].id, "a")
    decided = ledger.submit(check.id, "a", Verdict(False, "contradicts U1", findings=("ref-old",)))
    assert (decided.status, decided.verdict) == (CHANGES_FOUND, CHANGES_FOUND) == ("changes_found", "changes_found")
    clean = ledger.open_quote_check(world["project"].id, world["node"].id, world["content"].reference_id, "ref-2")
    ledger.take_next(world["project"].id, "a")
    assert ledger.submit(clean.id, "a", Verdict(True, "none")).status == PASSED


def test_skip_decides_a_pending_review_without_a_reviewer_and_it_does_not_gate(make_ledger, world):
    """Build log #144: an evidence check switched off in config."""
    ledger = make_ledger()
    record = open_one(ledger, world)
    skipped = ledger.skip(record.id, "evidence check of Solutions citing user quotes is off in config")
    assert (skipped.status, skipped.verdict, skipped.reason) == (
        "skipped", "skipped", "evidence check of Solutions citing user quotes is off in config")
    assert skipped.decided_at is not None and ledger.blocking_in_project(world["project"].id) == []
    assert ledger.take_next(world["project"].id, "a") is None
    with pytest.raises(Conflict):
        ledger.skip(record.id, "again")


def test_rekey_moves_every_record_of_an_element_to_its_new_key_and_keeps_why_it_was_opened(make_ledger, world):
    """Build log #143: a type change gives the element a new id; its history follows."""
    ledger = make_ledger()
    record = ledger.open_element(world["project"].id, world["node"].id, "1#C1", "v1",
                                 JudgedSubject("TTL is 72 hours", (), "submitted"))
    ledger.rekey("1#C1", "1#G1")
    assert ledger.for_item("1#C1") == []
    assert [(r.id, r.because) for r in ledger.for_item("1#G1")] == [(record.id, "submitted")]


# supersede (build log #100): supersede reviews and the all-quotes check are records too
def test_document_supersede_packet_compares_old_cited_lines_with_the_newer_copy(make_ledger, world):
    references = world["references"]
    references.storage.save(Reference("ref-doc2", "document", "a\nnew intro\nTTL is 24 hours\nc", "sha-2"))
    references.supersede("ref-doc", "ref-doc2")
    ledger = make_ledger()
    record = ledger.open_supersede(world["project"].id, world["node"].id, world["content"].reference_id,
                                   "ref-doc", "ref-doc2", JudgedSubject("TTL is 72 hours", ("ref-doc:2-2",)))
    assert (record.target_kind, record.against_reference_id, record.replaces_reference_id) == \
        ("supersede", "ref-doc2", "ref-doc")
    assert record.judged_statement == "TTL is 72 hours"
    assert [r.id for r in ledger.blocking_in_project(world["project"].id)] == [record.id]    # gates like content
    packet = ledger.take_next(world["project"].id, "reviewer-a")
    assert (packet.kind, packet.against_reference_id, packet.against_text, packet.subject) == \
        ("supersede", "ref-doc2", "a\nnew intro\nTTL is 24 hours\nc", None)
    [comparison] = packet.comparisons
    assert (comparison.old_text, comparison.new_text, comparison.new_start) == \
        ("TTL is 72 hours", "new intro\nTTL is 24 hours", 2)
    assert packet.claim_text.startswith("TTL is 72 hours")
    assert [c.quoted_text for c in packet.citations] == ["Use 72 hours.", "TTL is 72 hours"]   # as cited


def test_quote_supersede_packet_carries_the_newer_statement(make_ledger, world):
    references, tree = world["references"], world["tree"]
    newer = references.store_user_exchange("s-2", "Make it 24 hours.", "Still 72 hours?", "2026-11-30T17:00:02+00:00")
    other = tree.create(world["node"].id, "other", "walkthroughs", "o")
    tree.add_content(other.id, f"Entries live 24 hours [{newer.id}:2-2]", ("requirement",), "planner-1")
    references.supersede(world["user"].id, newer.id)
    ledger = make_ledger()
    ledger.open_supersede(world["project"].id, world["node"].id, world["content"].reference_id,
                          world["user"].id, newer.id, JudgedSubject("TTL is 72 hours"))
    packet = ledger.take_next(world["project"].id, "reviewer-a")
    assert (packet.kind, packet.subject.quoted_text, packet.subject.pre_text) == \
        ("supersede", "Make it 24 hours.", "Still 72 hours?")
    assert packet.citations[0].quoted_text == "Use 72 hours." and packet.comparisons == ()


def test_quote_check_packet_lists_every_other_user_quote_cited_in_the_project(make_ledger, world):
    references, tree = world["references"], world["tree"]
    newer = references.store_user_exchange("s-2", "Make it 24 hours.", "Still 72 hours?", "2026-11-30T17:00:03+00:00")
    other = tree.create(world["node"].id, "other", "walkthroughs", "o")
    item = tree.add_content(other.id, f"Entries live 24 hours [{newer.id}:2-2]", ("requirement",), "planner-1")
    ledger = make_ledger()
    record = ledger.open_quote_check(world["project"].id, other.id, item.reference_id, newer.id)
    assert record.target_kind == "quote_check" and ledger.blocking_in_project(world["project"].id) == []
    packet = ledger.take_next(world["project"].id, "reviewer-a")
    assert (packet.kind, packet.subject.quoted_text, packet.subject.pre_text) == \
        ("quote_check", "Make it 24 hours.", "Still 72 hours?")
    assert [(c.citation.reference_id, c.quoted_text) for c in packet.citations] == \
        [(world["user"].id, "Use 72 hours.")]
    decided = ledger.submit(record.id, "reviewer-a", Verdict(False, "changes U1", findings=(world["user"].id,)))
    assert decided.findings == (world["user"].id,)


# 10
def test_10_packet_inlines_the_quotes(make_ledger, world):
    ledger = make_ledger()
    record = open_one(ledger, world)
    assert (record.target_kind, record.subject_version) == ("element", "v1")
    packet = ledger.take_next(world["project"].id, "reviewer-a")
    assert packet.review_id == record.id
    assert (packet.node_title, packet.node_context_summary) == ("cache lifetime", "How long entries live.")
    assert (packet.kind, packet.element_id, packet.element_type, packet.structure, packet.judge_type) == (
        "element", "G1", "Goal", "supported by: Sn1", True)
    assert packet.claim_text.startswith("TTL is 72 hours")
    user, doc = packet.citations
    assert (user.origin, user.quoted_text) == ("user_exchange", "Use 72 hours.")
    assert user.pre_text == "How long should entries live?"
    assert user.full_text == "Use 72 hours."     # the user's input only; the agent's text stays in pre_text
    assert (doc.origin, doc.quoted_text, doc.pre_text, doc.full_text) == ("document", "TTL is 72 hours", "", "")


# roadmap step 12: the gap check before a task starts
def open_gap(ledger, world, version="v1"):
    node = world["node"]
    return ledger.open_gap_check(world["project"].id, node.id, f"{world['project'].id}#gap-N{node.id}", version)


def test_a_gap_check_is_pending_its_packet_is_the_worker_brief_and_it_never_gates(make_ledger, world):
    ledger = make_ledger()
    check = open_gap(ledger, world)
    assert (check.status, check.target_kind, check.subject_version) == (PENDING, "gap_check", "v1")
    assert ledger.blocking_in_project(world["project"].id) == []
    packet = ledger.take_next(world["project"].id, "a")
    assert (packet.kind, packet.node_title) == ("gap_check", "cache lifetime")
    assert packet.claim_text == f"WORKER BRIEF of task {world['node'].id}"


def test_a_gap_check_that_finds_gaps_fails_with_them_and_the_admin_can_override_it(make_ledger, world):
    ledger = make_ledger()
    check = open_gap(ledger, world)
    ledger.take_next(world["project"].id, "a")
    decided = ledger.submit(check.id, "a", Verdict(False, "2 gaps", findings=("where: no file path",
                                                                               "done: no test command")))
    assert (decided.status, decided.findings) == (FAILED, ("where: no file path", "done: no test command"))
    assert ledger.blocking_in_project(world["project"].id) == []
    assert ledger.override(check.id, "the worker can ask").status == OVERRIDDEN
