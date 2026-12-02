"""A node names the preset its worker's rules come from (build log #171): set by the planner through UpdateNode,
matched to a known preset without case, cleared with "", refused when unknown."""
import pytest

from planning_system.contract import Invalid, Principal
from planning_system.server import commands as C
from planning_system.server.commands.command_runner import CommandRunner
from planning_system.server.commands.fakes import FixedServicesFactory, fake_services
from planning_system.server.commands.request_authorizer import RequestAuthorizer
from planning_system.server.storage.fakes import InMemoryStorage

KNOWN = ("Careful developer", "Tech spike", "Bug fix")


@pytest.fixture
def world():
    storage = InMemoryStorage()
    services = fake_services(storage.stores)
    project = services.tree.create(None, "P", "what we're doing", "p")
    task = services.tree.create(project.id, "T", "high-level plan", "t")
    runner = CommandRunner(storage.transactions, storage.stores_for, FixedServicesFactory(services),
                           RequestAuthorizer())
    return runner, Principal("planner-1", "planner", project.id), task


def test_planner_sets_and_clears_a_node_preset(world):
    runner, planner, task = world
    assert runner.run(C.UpdateNode(task.id, {"preset": "bug FIX"}, KNOWN), planner).preset == "Bug fix"
    assert runner.run(C.GetNode(task.id), planner).preset == "Bug fix"
    assert runner.run(C.UpdateNode(task.id, {"preset": ""}, KNOWN), planner).preset is None


def test_unknown_preset_is_refused_with_the_list(world):
    runner, planner, task = world
    with pytest.raises(Invalid, match="no preset 'Nope'; presets: Careful developer, Tech spike, Bug fix"):
        runner.run(C.UpdateNode(task.id, {"preset": "Nope"}, KNOWN), planner)
