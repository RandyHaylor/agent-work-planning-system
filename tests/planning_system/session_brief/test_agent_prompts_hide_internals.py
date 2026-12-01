"""Build log #156 (spec 05-spec-capture-key-hardening.md section 1): what planner and worker agents read names only
their own commands, never the capture key, the client home, config, the database or operator docs."""
import json
import re
from pathlib import Path

import pytest

from planning_system.contract import Forbidden
from planning_system.local_client.client_credentials.fakes import InMemoryClientCredentials
from planning_system.local_client.quote_capture.production_ports import StoredQuoteKey
from planning_system.server.domain.project_tree.fakes import FakeProjectTree, InMemoryTreeStorage, TickingClock
from planning_system.server.domain.references.fakes import FakeReferenceLibrary
from planning_system.server.domain.session_brief import PLANNER, WORKER, SessionBriefWriter

DATA = Path(__file__).resolve().parents[3] / "planning_system" / "prompt_builder" / "data"
INTERNALS = re.compile(r"quote.?key|capture.?key|client.home|planning-client|PLANNING_[A-Z_]+|RUNNING\.md|"
                       r"postgres|database|\bDSN\b|keyring|config/|\.json\b|exchanges\.jsonl|credentials quote",
                       re.IGNORECASE)


class NoHistories:
    def node_histories(self, node_id):
        return ()


@pytest.mark.parametrize("role", [PLANNER, WORKER])
def test_1_briefs_name_no_internals(role):
    refs = FakeReferenceLibrary()
    tree = FakeProjectTree(InMemoryTreeStorage(), refs, TickingClock())
    project = tree.create(None, "Maze game", "what we're doing", "summary")
    task = tree.create(project.id, "Grid", "definition of done", "summary")
    text = SessionBriefWriter(tree, refs, NoHistories()).brief(task.id, role, ("One", "Two")).text
    assert INTERNALS.findall(text) == []


def test_2_planner_and_worker_injections_name_no_internals():
    injections = json.loads((DATA / "session-injections.json").read_text())["injections"]
    for injection in injections:
        if set(injection["applies_to"]) & {"planner", "worker"}:
            assert INTERNALS.findall(injection["text"]) == [], injection["id"]


@pytest.mark.parametrize("preset", ["planner.json", "worker.json"])
def test_3_role_guidance_names_no_internals(preset):
    categories = json.loads((DATA / "rule-categories.json").read_text())
    texts = {o["optionId"]: o["fullText"] for c in categories["categories"] for o in c["options"]}
    chosen = json.loads((DATA / "presets" / preset).read_text())
    for option_id in re.findall(r'"optionId":\s*"([^"]+)"', json.dumps(chosen)):
        assert INTERNALS.findall(texts.get(option_id, "")) == [], option_id


def test_2b_sandboxing_is_suggested_to_the_admin_agent_only():
    """Build log #159: the operator's admin/setup agent is told isolation is the implementer's responsibility."""
    injections = json.loads((DATA / "session-injections.json").read_text())["injections"]
    sandboxing = [i for i in injections if i["id"] == "sandboxing-is-the-implementers-responsibility"]
    assert len(sandboxing) == 1 and sandboxing[0]["applies_to"] == ["admin"]
    assert "not a feature of this system" in sandboxing[0]["text"]


def test_4_capture_not_set_up_tells_the_agent_to_ask_the_operator():
    with pytest.raises(Forbidden) as error:
        StoredQuoteKey(InMemoryClientCredentials()).quote_key()
    assert str(error.value) == "evidence capture is not set up on this machine; tell the operator"
