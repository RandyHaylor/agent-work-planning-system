"""A content write names exactly one item: an element by its id (G1, Sn2), a proposal by its number on the node. Items
with the same text share one stored reference, so a reference id never names an item (maze run 2, build log #139: a
replace by a shared reference rewrote twelve Solutions into one id and every read failed with "identifier 'Sn8' is
used twice"). A write that would leave the project's argument ill-formed is refused and nothing is stored."""
import pytest

from planning_system.contract import Invalid, NotFound
from planning_system.server.domain.project_tree.fakes import InMemoryTreeStorage

from tests.planning_system.end_to_end.gsn_world import chain, start
from tests.planning_system.end_to_end.test_end_to_end_in_process import api, http  # noqa: F401  (fixtures)

SAME = "the user asked for it"


def _setup(api, http):
    admin, project, reviewer = start(api, http)
    module = chain(admin, reviewer, project)
    pid = project["id"]
    user = api.with_token(admin.mint_quote_key("laptop")["token"]).store_user_exchange(
        "s-1", "Entries live 24 hours.", "How long do entries live?", "2026-11-30T17:00:01+00:00")
    planner = api.with_token(admin.mint_credential("planner", pid, None, "planner-1")["token"])
    for text in ("Entries live 24 hours.", "Entries are purged at start."):
        planner.add_content(module["id"], text, gsn_type="Goal")
    first = planner.add_content(module["id"], SAME, gsn_type="Solution", references=[user["citation"]], under="G1")
    second = planner.add_content(module["id"], SAME, gsn_type="Solution", references=[user["citation"]], under="G2")
    return admin, planner, module, pid, user, first, second


def _by_element(client, node_id):
    return {item["element_id"]: item for item in client.content_list(node_id)}


def test_replace_and_withdraw_change_only_the_named_element(api, http):
    admin, planner, module, pid, user, first, second = _setup(api, http)
    assert first["reference_id"] == second["reference_id"]                  # one stored text, two items
    assert (first["item"], second["item"]) == ("Sn1", "Sn2")

    planner.replace_content(module["id"], "Sn2", "Purging at start was asked for", references=[user["citation"]])
    items = _by_element(planner, module["id"])
    assert (items["Sn1"]["text"], items["Sn1"]["under"]) == (SAME, "G1")
    assert (items["Sn2"]["text"], items["Sn2"]["under"]) == ("Purging at start was asked for", "G2")
    assert admin.get_reference(first["reference_id"])["text"] == SAME       # the shared text is not superseded
    assert {e["id"] for e in admin.argument_show(pid)["elements"]} >= {"Sn1", "Sn2"}

    planner.withdraw_content(module["id"], "Sn1", "No longer needed.", gsn_type="Justification")
    items = _by_element(planner, module["id"])
    assert (items["Sn1"]["status"], items["Sn2"]["status"]) == ("withdrawn", "open")
    assert "Sn1" not in {e["id"] for e in admin.argument_show(pid)["elements"]}


def test_a_reference_id_or_unknown_item_names_nothing(api, http):
    admin, planner, module, pid, user, first, second = _setup(api, http)
    with pytest.raises(NotFound):
        planner.replace_content(module["id"], first["reference_id"], "x")
    with pytest.raises(NotFound):
        planner.withdraw_content(module["id"], "Sn9", "gone", gsn_type="Justification")


def test_a_proposal_is_named_by_its_number_on_the_node(api, http):
    admin, planner, module, pid, user, first, second = _setup(api, http)
    worker = api.with_token(planner.assign(module["id"], "worker-1")["worker_token"])
    one = worker.add_content(module["id"], "Purge on start", ["note"])
    two = worker.add_content(module["id"], "Purge on start", ["note"])
    assert one["reference_id"] == two["reference_id"] and one["item"] != two["item"]
    worker.replace_content(module["id"], two["item"], "Purge on start and hourly")
    texts = {item["item"]: item["text"] for item in worker.content_list(module["id"])}
    assert (texts[one["item"]], texts[two["item"]]) == ("Purge on start", "Purge on start and hourly")


def test_a_write_that_leaves_the_argument_ill_formed_is_refused(api, http, monkeypatch):
    """The check runs on what was actually stored, not on a model of it: a storage that wrote the change into every
    item sharing the text (the old bug) is caught before the request succeeds."""
    admin, planner, module, pid, user, first, second = _setup(api, http)
    real = InMemoryTreeStorage.replace_content

    def into_every_solution(self, node_id, number, content):
        for item in self.content(node_id):
            if item.element is not None and item.element.gsn_type == "Solution":
                real(self, node_id, item.number, content)

    monkeypatch.setattr(InMemoryTreeStorage, "replace_content", into_every_solution)
    with pytest.raises(Invalid, match="used twice"):
        planner.replace_content(module["id"], "Sn2", "Purging at start was asked for")
