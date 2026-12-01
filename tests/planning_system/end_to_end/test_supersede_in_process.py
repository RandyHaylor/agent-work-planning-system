"""The supersede flow: newer evidence supersedes the old at once (the old stays as history), then the submitted
elements with the old reference in their evidence are reviewed against the newer one. User 2026-11-28: "you don't do
that checks before the superseding item is applied, and you supersede you don't replace. Once a superseding user or
document reference is added then things get reviewed. The incoming citation is not contingent on the reviews";
"Every new cited user quote means seeing all user quotes and the new one to see if there's a match." Real api_client
through the real app, in-memory stores."""
import pytest

from planning_system.contract import Conflict, Forbidden, Invalid

from tests.planning_system.end_to_end.gsn_world import chain, decide_all, pass_all, passed_node, start
from tests.planning_system.end_to_end.test_end_to_end_in_process import api, http  # noqa: F401  (fixtures)


def _world(api, http):
    admin, project, reviewer = start(api, http)
    parent = chain(admin, reviewer, project)
    first = passed_node(admin, reviewer, parent["id"], "cache lifetime", "build", "How long entries live.",
                        project["id"])
    second = passed_node(admin, reviewer, parent["id"], "cache sizing", "build", "How big the cache is.",
                         project["id"])
    planner = api.with_token(admin.mint_credential("planner", project["id"], None, "planner-1")["token"])
    worker = api.with_token(planner.assign(first["id"], "worker-1")["worker_token"])
    quote = api.with_token(admin.mint_quote_key("laptop")["token"])
    return admin, planner, worker, reviewer, quote, project, parent, first, second


def test_a_contradicting_user_quote_supersedes_the_old_one_at_once_then_citing_elements_are_reviewed(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:01+00:00")["reference_id"]
    item = planner.add_content(first["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{old}:2-2]"])
    worker.add_content(first["id"], f"Report: set the TTL to 72 hours [{old}:2-2]", ["requirement"])   # proposal
    planner.submit_node(first["id"])
    pass_all(reviewer, project["id"])
    new = quote.store_user_exchange("s-1", "Make it 24 hours.", "Is 72 hours still right?", "2026-11-30T17:00:02+00:00")["reference_id"]
    planner.add_content(second["id"], "Cache size is 24 hours of entries", gsn_type="Goal",
                        references=[f"[{new}:2-2]"])
    assert planner.list_reviews(project["id"], "pending") == []        # a draft: no check yet
    planner.submit_node(second["id"])

    checked = decide_all(reviewer, project["id"], lambda p: (
        p["kind"] == "element", "replaces 72 hours with 24" if p["kind"] == "quote_check" else "ok",
        [old] if p["kind"] == "quote_check" else []))
    [check] = [p for p in checked if p["kind"] == "quote_check"]       # the all-quotes check of the new quote
    assert check["subject"]["quoted_text"] == "Make it 24 hours."
    assert [c["quoted_text"] for c in check["citations"]] == ["Use 72 hours."]

    # superseded at once; the old quote stays as history
    assert planner.get_reference(old)["superseded_note"]
    assert "Use 72 hours." in planner.reference_lines(old, 2, 2)["text"]
    # every submitted element with the old quote in its evidence gets a review against the newer one (here G1, which
    # cites it itself); the worker's proposal is not claim-reviewed
    records = [r for r in planner.list_reviews(project["id"], "failed") if r["target_kind"] != "quote_check"]
    assert [(r["target_kind"], r["content_reference_id"], r["replaces_reference_id"], r["against_reference_id"])
            for r in records] == [("supersede", f"{project['id']}#G1", old, new)]
    # the gate holds new nodes until they pass
    with pytest.raises(Conflict):
        planner.create_node(parent["id"], "cache eviction", "build", "When entries go.")

    # fixed like any failed review: the author makes claim and references line up, then submits again
    with pytest.raises(Invalid):
        planner.replace_content(first["id"], item["item"], "Entries live 72 hours",
                                references=[f"[{old}:2-2]"])
    planner.replace_content(first["id"], item["item"], "Entries live 24 hours", references=[f"[{new}:2-2]"])
    planner.submit_node(first["id"])
    pass_all(reviewer, project["id"])
    still = [r for r in planner.list_reviews(project["id"], "failed")]
    assert all(r["content_reference_id"] != f"{project['id']}#G1" for r in still)


def test_the_supersede_packet_carries_the_claim_as_cited_and_the_newer_quote(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:03+00:00")["reference_id"]
    planner.add_content(first["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{old}:2-2]"])
    planner.submit_node(first["id"])
    pass_all(reviewer, project["id"])
    new = quote.store_user_exchange("s-1", "Make it 24 hours.", "Is 72 hours still right?", "2026-11-30T17:00:04+00:00")["reference_id"]
    planner.add_content(second["id"], "Cache size is 24 hours of entries", gsn_type="Goal",
                        references=[f"[{new}:2-2]"])
    planner.submit_node(second["id"])
    packets = decide_all(reviewer, project["id"], lambda p: (
        p["kind"] != "quote_check", "x", [old] if p["kind"] == "quote_check" else []))
    packet = next(p for p in packets if p["kind"] == "supersede")
    assert (packet["element_id"], packet["claim_text"]) == ("G1", "Entries live 72 hours")
    assert packet["subject"]["quoted_text"] == "Make it 24 hours."
    assert packet["subject"]["pre_text"] == "Is 72 hours still right?"
    assert [c["quoted_text"] for c in packet["citations"]] == ["Use 72 hours."]       # as it was cited
    # the element can't keep citing the superseded quote: it is fixed to cite the newer one
    with pytest.raises(Invalid) as error:
        planner.replace_content(first["id"], planner.content_list(first["id"])[0]["item"], "Entries live 72h")
    assert f"cite {new}" in str(error.value)


def test_added_detail_is_not_a_contradiction_and_unknown_quotes_are_ignored(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?", "2026-11-30T17:00:05+00:00")["reference_id"]
    planner.add_content(first["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{old}:2-2]"])
    planner.submit_node(first["id"])
    pass_all(reviewer, project["id"])
    new = quote.store_user_exchange("s-1", "Also show a progress bar.", "Anything else?", "2026-11-30T17:00:06+00:00")["reference_id"]
    planner.add_content(second["id"], "Show a progress bar", gsn_type="Goal", references=[f"[{new}:2-2]"])
    planner.submit_node(second["id"])
    # the reviewer named a reference that is not an earlier user quote of the project: ignored, nothing superseded
    decide_all(reviewer, project["id"], lambda p: (p["kind"] != "quote_check", "x", ["ref-unknown", new]))
    assert planner.get_reference(old).get("superseded_note") is None
    assert planner.get_reference(new).get("superseded_note") is None
    assert planner.list_reviews(project["id"], "pending") == []


def test_the_quote_said_later_supersedes_the_one_said_earlier_whatever_order_they_were_cited_in(api, http):
    """Live probe 2026-12-01 (build log #167): the answer said at 17:02 was checked as "new" against one said at
    17:04 because it was cited later. Build log #100: a newer statement of the user supersedes an older one."""
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    later = quote.store_user_exchange("s-1", "Make it 24 hours.", "Is 72 hours still right?",
                                      "2026-12-01T17:04:00+00:00")["reference_id"]
    earlier = quote.store_user_exchange("s-1", "Use 72 hours.", "How long should entries live?",
                                        "2026-12-01T17:02:00+00:00")["reference_id"]
    assert planner.get_reference(later)["metadata"]["captured_at"] == "2026-12-01T17:04:00+00:00"
    planner.add_content(first["id"], "Entries live 24 hours", gsn_type="Goal", references=[f"[{later}:2-2]"])
    planner.submit_node(first["id"])
    pass_all(reviewer, project["id"])
    planner.add_content(second["id"], "Cache size is 72 hours of entries", gsn_type="Goal",
                        references=[f"[{earlier}:2-2]"])                     # the earlier-said quote, cited last
    planner.submit_node(second["id"])

    checked = decide_all(reviewer, project["id"], lambda p: (
        p["kind"] == "element", "72 vs 24" if p["kind"] == "quote_check" else "ok",
        [later] if p["kind"] == "quote_check" else []))
    [check] = [p for p in checked if p["kind"] == "quote_check"]
    assert check["subject"]["said_at"] == "2026-12-01T17:02:00+00:00"
    assert [c["said_at"] for c in check["citations"]] == ["2026-12-01T17:04:00+00:00"]

    assert planner.get_reference(later).get("superseded_note") is None          # the later answer stands
    assert planner.get_reference(earlier)["superseded_note"]
    records = [r for r in planner.list_reviews(project["id"], "failed") if r["target_kind"] == "supersede"]
    assert [(r["content_reference_id"], r["replaces_reference_id"], r["against_reference_id"]) for r in records] \
        == [(f"{project['id']}#G2", earlier, later)]                         # the element citing the earlier one


def test_the_planner_marks_a_newer_document_copy_as_superseding(api, http, tmp_path):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "guide.txt").write_text("Cache guide\nEntries expire after seventy two hours.\n")
    (tmp_path / "b" / "guide.txt").write_text("Cache guide\nEntries expire after one day.\nDeprecated: TTL.\n")
    [loaded] = planner.reader_load(file_path=tmp_path / "a" / "guide.txt")
    cited = planner.reader_cite(loaded["cache_id"], 2, 2)
    planner.add_content(second["id"], "The guide says entries expire after 72 hours", gsn_type="Goal",
                        references=[cited["citation"]])
    planner.submit_node(second["id"])
    pass_all(reviewer, project["id"])
    [again] = planner.reader_load(file_path=tmp_path / "b" / "guide.txt")
    assert [r["id"] for r in again["related_references"]["same_source"]] == [cited["reference_id"]]   # search first
    newer = planner.reader_cite(again["cache_id"], 2, 2)
    assert planner.list_reviews(project["id"], "pending") == []            # citing a newer copy changes nothing

    with pytest.raises(Forbidden):
        worker.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])
    marked = planner.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])
    assert planner.get_reference(cited["reference_id"])["superseded_note"]
    packets = {p["element_id"]: p for p in decide_all(reviewer, project["id"], lambda p: (True, "ok", []))}
    assert {p["review_id"] for p in packets.values()} == set(marked["review_ids"])
    packet = packets["G1"]
    assert packet["kind"] == "supersede" and packet["claim_text"] == "The guide says entries expire after 72 hours"
    assert packet["comparisons"][0]["old_text"] == "Entries expire after seventy two hours."
    assert packet["comparisons"][0]["new_text"].startswith("Entries expire after one day.")
    assert "Deprecated: TTL." in packet["against_text"] and packet["subject"] is None
    with pytest.raises(Invalid):                                           # already superseded
        planner.supersede_reference(project["id"], cited["reference_id"], newer["reference_id"])


def test_document_supersede_is_for_documents_only(api, http):
    admin, planner, worker, reviewer, quote, project, parent, first, second = _world(api, http)
    old = quote.store_user_exchange("s-1", "Use 72 hours.", "How long?", "2026-11-30T17:00:07+00:00")["reference_id"]
    new = quote.store_user_exchange("s-1", "Use 24 hours.", "Sure?", "2026-11-30T17:00:08+00:00")["reference_id"]
    planner.add_content(first["id"], "Entries live 72 hours", gsn_type="Goal", references=[f"[{old}:2-2]"])
    with pytest.raises(Invalid):
        planner.supersede_reference(project["id"], old, new)
