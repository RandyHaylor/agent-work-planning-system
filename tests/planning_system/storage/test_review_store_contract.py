"""ReviewStoragePort contract [in-memory fake, Postgres], and spec test 9's concurrency case on real
Postgres: two connections taking at once never get the same record (SKIP LOCKED)."""
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from planning_system.server.domain.content_review.fakes import InMemoryReviewStorage, TickingClock
from planning_system.server.domain.content_review.ports import ReviewStoragePort
from planning_system.server.domain.content_review.review_ledger import ReviewLedgerService
from planning_system.server.domain.content_review.types import (FAILED, PENDING, TAKEN, ReviewedWith, ReviewRecord,
                                                                ReviewSubject, Verdict)
from planning_system.server.storage import PostgresReviewStore
from planning_system.server.storage.postgres_review_store import CONTENT_REVIEWS

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def record(id, project_id=1, node_id=10, status=PENDING, created=0, **kw):
    base = dict(id=id, project_id=project_id, node_id=node_id, content_reference_id=f"ref-{id}",
                status=status, reviewer=None, taken_at=None, reason="",
                suggested_title=None, created_at=T0 + timedelta(seconds=created), decided_at=None)
    base.update(kw)
    return ReviewRecord(**base)


@pytest.fixture(params=["fake", "real"])
def review_store(request):
    if request.param == "fake":
        return InMemoryReviewStorage()
    return PostgresReviewStore(request.getfixturevalue("connection"))


def test_store_implements_the_port():
    assert issubclass(PostgresReviewStore, ReviewStoragePort)


def test_round_trip_save_and_find(review_store):
    review_store.add(record("rev-2", created=2))
    review_store.add(record("rev-1", created=1, node_id=11))
    review_store.add(record("rev-3", project_id=2, status=FAILED))
    assert review_store.get("rev-1") == record("rev-1", created=1, node_id=11)
    assert review_store.get("rev-x") is None
    assert [r.id for r in review_store.find(project_id=1)] == ["rev-1", "rev-2"]
    assert [r.id for r in review_store.find(statuses=[FAILED])] == ["rev-3"]
    assert [r.id for r in review_store.find(node_id=11)] == ["rev-1"]
    assert [r.id for r in review_store.find(content_reference_id="ref-rev-2")] == ["rev-2"]
    taken = record("rev-2", created=2, status=TAKEN, reviewer="a", taken_at=T0)
    review_store.save(taken)
    assert review_store.get("rev-2") == taken
    assert review_store.lock_oldest_pending(1).id == "rev-1"
    assert [r.id for r in review_store.taken_before(T0 + timedelta(seconds=1))] == ["rev-2"]
    assert review_store.taken_before(T0) == []


def test_supersede_and_quote_check_round_trip(review_store):
    """target_kind, against / replaces reference, findings."""
    sup = record("rev-s", target_kind="supersede", against_reference_id="ref-new", replaces_reference_id="ref-old")
    check = record("rev-q", target_kind="quote_check", against_reference_id="ref-q", findings=("ref-a", "ref-b"))
    review_store.add(sup)
    review_store.add(check)
    review_store.add(record("rev-c"))
    assert review_store.get("rev-s") == sup and review_store.get("rev-q") == check
    assert review_store.get("rev-c").target_kind == "element"
    assert [r.id for r in review_store.find(target_kind="quote_check")] == ["rev-q"]


def test_reviewed_with_round_trip(review_store):
    """The reviewer of a submitted verdict (build log #70)."""
    decided = record("rev-w", status=FAILED, reason="[per_sentence] ok; [bulk] no", reviewed_with=ReviewedWith(
        "claude_code", "haiku", "haiku-compare", "both", "abc123def456"))
    review_store.add(decided)
    review_store.add(record("rev-none"))
    assert review_store.get("rev-w") == decided
    assert review_store.get("rev-none").reviewed_with is None


def test_judged_subject_and_kept_verdict_round_trip(review_store):
    """What a review judged and its decided verdict after it was superseded (build log #138)."""
    judged = record("rev-j", status="superseded", verdict=FAILED, reason="says 72, not 24",
                    judged_statement="Entries live 24 hours", judged_references=("ref-q:1-1", "ref-d:2-3"))
    review_store.add(judged)
    review_store.add(record("rev-plain"))
    assert review_store.get("rev-j") == judged
    plain = review_store.get("rev-plain")
    assert (plain.judged_statement, plain.judged_references, plain.verdict) == ("", (), None)


def test_override_note_round_trips(review_store):
    """The admin's override (build log #142)."""
    over = record("rev-o", status="overridden", verdict=FAILED, reason="no", override_note="user confirmed",
                  overridden_at=T0, because="re-review: G2 (under it) changed")
    review_store.add(over)
    review_store.add(record("rev-plain"))
    assert review_store.get("rev-o") == over
    assert (review_store.get("rev-plain").override_note, review_store.get("rev-plain").overridden_at) == ("", None)


def test_ledger_stores_the_verdicts_reviewer():
    ledger = ReviewLedgerService(InMemoryReviewStorage(), None, None, TickingClock(), None, None)
    ledger._storage.add(record("rev-l", status=TAKEN, reviewer="r1", taken_at=T0))
    with_ = ReviewedWith("local_llm", "gemma", "local", "per_sentence", "v1")
    assert ledger.submit("rev-l", "r1", Verdict(True, "ok", reviewed_with=with_)).reviewed_with == with_


def test_two_connections_never_take_the_same_record(engine):
    project = secrets.randbits(40)
    with engine.begin() as conn:
        store = PostgresReviewStore(conn)
        store.add(record(f"rev-a-{project}", project_id=project, created=1))
        store.add(record(f"rev-b-{project}", project_id=project, created=2))
    try:
        with engine.connect() as first, engine.connect() as second, engine.connect() as third:
            t1, t2, t3 = first.begin(), second.begin(), third.begin()
            a = PostgresReviewStore(first).lock_oldest_pending(project)
            b = PostgresReviewStore(second).lock_oldest_pending(project)
            assert a is not None and b is not None and a.id != b.id
            assert PostgresReviewStore(third).lock_oldest_pending(project) is None
            t1.rollback()
            t2.rollback()
            t3.rollback()
    finally:
        with engine.begin() as conn:
            conn.execute(delete(CONTENT_REVIEWS).where(CONTENT_REVIEWS.c.project_id == project))


def test_two_ledgers_on_two_connections_take_different_records(engine):
    """The real ledger end to end on Postgres: concurrent take_next in two open transactions."""
    project = secrets.randbits(40)
    with engine.begin() as conn:
        store = PostgresReviewStore(conn)
        for name, created in (("x", 1), ("y", 2)):
            store.add(record(f"rev-{name}-{project}", project_id=project, created=created,
                             content_reference_id="ref-none"))

    def subject(record):                              # packet building reads this
        return ReviewSubject("t", "c", "no citations", ())

    def ledger(conn):
        return ReviewLedgerService(PostgresReviewStore(conn), None, None, TickingClock(), subject, lambda p: [])

    try:
        with engine.connect() as first, engine.connect() as second:
            t1, t2 = first.begin(), second.begin()
            a = ledger(first).take_next(project, "a")
            b = ledger(second).take_next(project, "b")
            assert a.review_id != b.review_id
            t1.commit()
            t2.commit()
        with engine.connect() as conn:
            taken = PostgresReviewStore(conn).find(project_id=project)
            assert {(r.status, r.reviewer) for r in taken} == {(TAKEN, "a"), (TAKEN, "b")}
    finally:
        with engine.begin() as conn:
            conn.execute(delete(CONTENT_REVIEWS).where(CONTENT_REVIEWS.c.project_id == project))
