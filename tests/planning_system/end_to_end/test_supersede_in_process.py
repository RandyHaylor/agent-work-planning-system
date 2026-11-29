"""The supersede flow: newer evidence supersedes the old at once (the old stays as history), then items citing the
old reference are reviewed against the newer one. User 2026-11-28: "you don't do that checks before the superseding item is applied, and you supersede
you don't replace. Once a superseding user or document reference is added then things get reviewed. The incoming
citation is not contingent on the reviews"; "Every new cited user quote means seeing all user quotes and the new one
to see if there's a match." Real api_client through the real app, in-memory stores."""
import pytest

from planning_system.contract import Conflict, Forbidden, Invalid

from tests.planning_system.end_to_end.test_end_to_end_in_process import (  # noqa: F401  (api, http: fixtures)
    ADMIN_PASSWORD, Reviews, _decide_all, api, http)


def _world(api, http):
    admin = api.with_token(api.start_admin_session(ADMIN_PASSWORD)["token"])
    project = admin.create_project("Cache service", "We are building a caching service.")
    parent = project
    for title, level in (("Plan", "high-level plan"), ("Design", "design"), ("Modules", "module specs")):
        parent = admin.create_node(parent["id"], title, level, f"{title} for the cache.")
    first = admin.create_node(parent["id"], "cache lifetime", "build", "How long entries live.")
    second = admin.create_node(parent["id"], "cache sizing", "build", "How big the cache is.")
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    review_task = planner.create_node(parent["id"], "citation review", "build", "Review claims.", labels=["review"])
    reviewer = Reviews(http, planner.assign(review_task["id"], "reviewer-1", "main")["worker_token"])
    planner.set_state(review_task["id"], "in_progress")
    worker = api.with_token(planner.assign(first["id"], "worker-1")["worker_token"])
    quote = api.with_token(admin.mint_quote_key("laptop")["token"])
    return admin, planner, worker, reviewer, quote, project, parent, first, second


def test_a_contradicting_user_quote_supersedes_the_old_one_at_once_then_citing_items_are_reviewed(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?")["reference_id"]
    item = planner.add_content(first["id"], f"Entries live 72 hours [{old}:2-2]", ["requirement"])
    worker.add_content(first["id"], f"Report: set the TTL to 72 hours [{old}:2-2]", ["requirement"])   # turn-in
    _decide_all(reviewer, project["id"], lambda p: (True, "ok", []))
    new = quote.store_user_exchange("s-1", "Make it 24 hours.", "Is 72 hours still right?")["reference_id"]
    planner.add_content(second["id"], f"Cache size is 24 hours of entries [{new}:2-2]", ["requirement"])

    check = reviewer.take(project["id"]).json()                 # the all-quotes check comes first
    assert check["kind"] == "quote_check" and check["subject"]["quoted_text"] == "Make it 24 hours."
    assert [c["quoted_text"] for c in check["citations"]] == ["Use 72 hours."]
    assert reviewer.verdict(check["review_id"], False, "replaces 72 hours with 24", None, [old]).status_code == 200
    content = reviewer.take(project["id"]).json()
    assert content["kind"] == "content" and reviewer.verdict(content["review_id"], True, "ok").status_code == 200

    # superseded at once; the old quote stays as history
    assert planner.get_reference(old)["superseded_note"]
    assert "Use 72 hours." in planner.reference_lines(old, 2, 2)["text"]
    # only the planner's item gets a review against the newer quote, with the quote-shaped question's inputs
    [record] = [r for r in planner.list_reviews(project["id"], "pending")]
    assert (record["target_kind"], record["content_reference_id"]) == ("supersede", item["reference_id"])
    assert (record["replaces_reference_id"], record["against_reference_id"]) == (old, new)
    # the gate holds new nodes until it passes
    with pytest.raises(Conflict):
        planner.create_node(parent["id"], "cache eviction", "build", "When entries go.")
    packet = reviewer.take(project["id"]).json()
    assert packet["kind"] == "supersede" and packet["claim_text"] == f"Entries live 72 hours [{old}:2-2]"
    assert packet["subject"]["quoted_text"] == "Make it 24 hours."
    assert packet["subject"]["pre_text"] == "Is 72 hours still right?"
    assert [c["quoted_text"] for c in packet["citations"]] == ["Use 72 hours."]       # as it was cited
    assert reviewer.verdict(packet["review_id"], False, "the user now says 24 hours").status_code == 200

    # fixed like any failed review: the author makes claim and references line up
    with pytest.raises(Invalid):
        planner.replace_content(first["id"], item["reference_id"], f"Entries live 72 hours [{old}:2-2]")
    planner.replace_content(first["id"], item["reference_id"], f"Entries live 24 hours [{new}:2-2]")
    _decide_all(reviewer, project["id"], lambda p: (True, "ok", []))
    assert planner.create_node(parent["id"], "cache eviction", "build", "When entries go.")


def test_added_detail_is_not_a_contradiction_and_unknown_quotes_are_ignored(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?")["reference_id"]
    planner.add_content(first["id"], f"Entries live 72 hours [{old}:2-2]", ["requirement"])
    _decide_all(reviewer, project["id"], lambda p: (True, "ok", []))
    new = quote.store_user_exchange("s-1", "Also show a progress bar.", "Anything else?")["reference_id"]
    planner.add_content(second["id"], f"Show a progress bar [{new}:2-2]", ["requirement"])
    # the reviewer named a reference that is not an earlier user quote of the project: ignored, nothing superseded
    _decide_all(reviewer, project["id"], lambda p: (p["kind"] != "quote_check", "x", ["ref-unknown", new]))
    assert planner.get_reference(old).get("superseded_note") is None
    assert planner.get_reference(new).get("superseded_note") is None
    assert planner.list_reviews(project["id"], "pending") == []


def test_the_planner_marks_a_newer_document_copy_as_superseding(api, http, tmp_path):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "guide.txt").write_text("Cache guide\nEntries expire after seventy two hours.\n")
    (tmp_path / "b" / "guide.txt").write_text("Cache guide\nEntries expire after one day.\nDeprecated: TTL.\n")
    [loaded] = planner.reader_load(file_path=tmp_path / "a" / "guide.txt")
    cited = planner.reader_cite(loaded["cache_id"], 2, 2)
    item = planner.add_content(second["id"], f"The guide says entries expire after 72 hours {cited['citation']}",
                               ["documentation"])
    _decide_all(reviewer, project["id"], lambda p: (True, "ok", []))
    [again] = planner.reader_load(file_path=tmp_path / "b" / "guide.txt")
    assert [r["id"] for r in again["related_references"]["same_source"]] == [cited["reference_id"]]   # search first
    newer = planner.reader_cite(again["cache_id"], 2, 2)
    assert planner.list_reviews(project["id"], "pending") == []            # citing a newer copy changes nothing

    with pytest.raises(Forbidden):
        worker.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])
    marked = planner.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])
    assert planner.get_reference(cited["reference_id"])["superseded_note"]
    [review_id] = marked["review_ids"]
    packet = reviewer.take(project["id"]).json()
    assert (packet["review_id"], packet["kind"]) == (review_id, "supersede")
    assert packet["comparisons"][0]["old_text"] == "Entries expire after seventy two hours."
    assert packet["comparisons"][0]["new_text"].startswith("Entries expire after one day.")
    assert "Deprecated: TTL." in packet["against_text"] and packet["subject"] is None
    assert packet["claim_text"] == item["text"]
    with pytest.raises(Invalid):                                           # already superseded
        planner.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])


def test_document_supersede_is_for_documents_only(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long?")["reference_id"]
    new = quote.store_user_exchange("s-1", "Use 24 hours.", "Sure?")["reference_id"]
    planner.add_content(first["id"], f"Entries live 72 hours [{old}:2-2]", ["requirement"])
    with pytest.raises(Invalid):
        planner.supersede_reference(project["id"], old, new)
