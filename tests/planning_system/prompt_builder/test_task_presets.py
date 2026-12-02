"""Task presets (spec 05-spec-prompt-builder.md "Task presets", build log #171): a session's rules come from the
preset of its node's task type, using the user's own shipped presets, against the fake and the real service."""
from __future__ import annotations

import json

import pytest

from planning_system.errors import NotFound
from planning_system.prompt_builder.ai_prompt_builder import ruleset
from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog, SHIPPED_DATA_FOLDER
from planning_system.prompt_builder.fakes import FakeGuidanceService
from planning_system.prompt_builder.role_guidance import GuidanceComposer, RolePresetMap, SessionInjections

ROLE_PRESETS = json.loads((SHIPPED_DATA_FOLDER / "role-presets.json").read_text())["rolePresets"]
INJECTIONS = json.loads((SHIPPED_DATA_FOLDER / "session-injections.json").read_text())["injections"]
USER_TASK_PRESETS = ("Quick developer", "Careful developer", "Careful dev manager", "Research", "Tech spike",
                     "Bug fix", "PR / diff review", "Comprehensive code review", "Small one-off", "Document writer")


@pytest.fixture(params=["fake", "real"])
def service(request, tmp_path):
    if request.param == "fake":
        return FakeGuidanceService(tmp_path, ROLE_PRESETS, INJECTIONS)
    return GuidanceComposer(RuleCatalog(user_folder=tmp_path), RolePresetMap(), SessionInjections())


def catalog():
    return RuleCatalog(user_folder=SHIPPED_DATA_FOLDER / "_unused")


def heading(category_id):
    return f"## {catalog().find_category(category_id)['categoryName']}"


def rule_headings(preset_name):
    return [heading(e["categoryId"]) for e in catalog().find_preset(preset_name)["entries"]
            if e.get("enabled", True) is not False]


@pytest.mark.parametrize("labels, expected", [
    ({"tech spike"}, "Tech spike"),
    ({"review"}, "Comprehensive code review"),
    ({"requirement request"}, "Research"),
    (set(), "Careful developer"),
])
def test_worker_default_comes_from_the_node_labels(service, labels, expected):
    choice = service.preset_choice("worker", None, labels)
    assert (choice.preset, choice.source) == (expected, "default")
    assert choice.reason


def test_the_node_preset_wins_over_its_labels(service):
    choice = service.preset_choice("worker", "bug fix", {"tech spike"})
    assert (choice.preset, choice.source) == ("Bug fix", "node")


def test_planner_and_admin_keep_their_role_preset_whatever_the_node_names(service):
    for role in ("planner", "admin"):
        assert service.preset_choice(role, "Tech spike", {"tech spike"}).preset == "Planner"


def test_dev_manager_takes_the_node_preset_else_its_role_preset(service):
    assert service.preset_choice("dev_manager", None, ()).preset == "Dev manager"
    assert service.preset_choice("dev_manager", "Careful dev manager", ()).preset == "Careful dev manager"


def test_unknown_node_preset_is_not_found(service):
    with pytest.raises(NotFound):
        service.preset_choice("worker", "No such preset", ())


def test_tech_spike_worker_gets_tech_spike_rules_plus_the_system_rules_and_no_sample_text(service):
    body = service.guidance_for("worker", None, {"tech spike"})
    assert body.template == "Tech spike"
    assert body.preset_source == "default"
    for line in rule_headings("Tech spike") + [heading("planning-references"), heading("planning-claims")]:
        assert line in body.text
    assert "three.js" not in body.text            # the preset's sample request (build log #21)
    assert heading("testing") not in body.text    # a careful-developer rule the spike preset leaves out
    for injection in INJECTIONS:
        if "worker" in injection["applies_to"]:
            assert injection["text"] in body.text


def test_build_task_worker_gets_the_same_rules_as_the_worker_preset(service):
    body = service.guidance_for("worker", None, ())
    assert body.template == "Careful developer"
    assert sorted(rule_headings("Worker")) == sorted(h for h in rule_headings("Worker") if h in body.text)
    assert "CSV" not in body.text


def test_every_user_task_preset_composes_for_a_worker(service):
    for name in USER_TASK_PRESETS:
        body = service.guidance_for("worker", name, ())
        assert (body.template, body.preset_source) == (name, "node")
        assert heading("planning-claims") in body.text


def test_role_preset_chosen_is_composed_unchanged(service):
    planner = catalog().find_preset("Planner")
    composed = ruleset.compose_prompt_text(catalog(), ruleset.new_ruleset(catalog(), planner))
    assert composed in service.guidance_for("planner").text


def test_planner_guidance_ends_with_the_preset_menu(service):
    text = service.guidance_for("planner").text
    menu = text[text.index("Task presets:"):]
    assert "planning nodes update NODE --preset" in menu
    assert "- Tech spike: Tech spike: prove one thing works" in menu
    for name in USER_TASK_PRESETS:
        assert f"- {name}" in menu
    assert "Task presets:" not in service.guidance_for("worker").text


def test_every_shipped_preset_has_a_description_and_every_default_exists():
    descriptions = json.loads((SHIPPED_DATA_FOLDER / "preset-descriptions.json").read_text())["descriptions"]
    names = {p["name"] for p in catalog().list_presets()}
    assert names == set(descriptions)
    defaults = json.loads((SHIPPED_DATA_FOLDER / "task-preset-defaults.json").read_text())
    named = [r["preset"] for rules in defaults["labelDefaults"].values() for r in rules]
    assert set(named) | set(defaults["fallback"].values()) <= names


def test_preset_names_lists_the_users_presets(service):
    assert set(USER_TASK_PRESETS) <= set(service.preset_names())
