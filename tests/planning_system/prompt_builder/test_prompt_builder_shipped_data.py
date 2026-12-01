"""The shipped data (spec test 9 plus build log #21/#22): runs for real now."""
from __future__ import annotations

import json

import pytest

from planning_system.prompt_builder.ai_prompt_builder import ruleset
from planning_system.prompt_builder.ai_prompt_builder.rule_catalog import RuleCatalog, SHIPPED_DATA_FOLDER

REPO_ROOT = SHIPPED_DATA_FOLDER.parents[2]


@pytest.fixture
def catalog(tmp_path):
    return RuleCatalog(user_folder=tmp_path / "empty")


def preset_names():
    index = json.loads((SHIPPED_DATA_FOLDER / "presets" / "index.json").read_text())
    return [json.loads((SHIPPED_DATA_FOLDER / "presets" / f).read_text())["name"] for f in index["presetFiles"]]


def test_category_ids_are_unique(catalog):
    ids = [c["categoryId"] for c in catalog.shipped_categories]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("name", preset_names())
def test_preset_references_only_existing_rules_and_composes(catalog, name):
    preset = catalog.find_preset(name)
    for entry in preset["entries"]:
        assert catalog.find_option(entry["categoryId"], entry["optionId"]), (name, entry)
    built = ruleset.new_ruleset(catalog, preset)
    assert built["rulesNotFound"] == []
    assert ruleset.compose_prompt_text(catalog, built).strip()


def test_every_role_maps_to_an_existing_preset(catalog):
    roles = json.loads((SHIPPED_DATA_FOLDER / "role-presets.json").read_text())["rolePresets"]
    assert set(roles) == {"planner", "dev_manager", "worker", "admin"}
    for preset_name in roles.values():
        assert catalog.find_preset(preset_name) is not None, preset_name


PLANNING_RULES = [("planning-references", "through-the-reader"), ("planning-claims", "gsn-cases-and-citations")]


def test_worker_preset_is_careful_developer_plus_reader_and_claim_rules_without_sample_task(catalog):
    worker = catalog.find_preset("Worker")
    careful = catalog.find_preset("Careful developer")
    worker_rules = [(e["categoryId"], e["optionId"]) for e in worker["entries"]]
    careful_rules = [(e["categoryId"], e["optionId"]) for e in careful["entries"]]
    assert [r for r in worker_rules if r not in PLANNING_RULES] == careful_rules
    assert all(rule in worker_rules for rule in PLANNING_RULES)
    assert "CSV" not in ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, worker))


@pytest.mark.parametrize("name", ["Planner", "Dev manager", "Worker"])
def test_planner_dev_manager_and_worker_get_the_gsn_and_citation_rule(catalog, name):
    """Build log #106, #124: agents are told GSN is our model (with attribution), that the node tree is the argument,
    how to write elements and proposals, draft then submit, the citation format, and that the reviewer judges every
    sentence and each element's GSN type."""
    entries = [(e["categoryId"], e["optionId"], e["enabled"]) for e in catalog.find_preset(name)["entries"]]
    assert ("planning-claims", "gsn-cases-and-citations", True) in entries
    text = ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, catalog.find_preset(name)))
    assert ("Our model is GSN, Goal Structuring Notation: the GSN Community Standard Version 3 of the Safety-Critical "
            "Systems Club (SCSC) Assurance Case Working Group [GSN_SWG], CC BY 4.0, https://scsc.uk/gsn") in text
    for term in ("Goal", "Strategy", "Solution", "Context", "Assumption", "Justification", "SupportedBy",
                 "InContextOf", "undeveloped", "Challenges", "Defeated", "The node tree is one GSN argument",
                 "planning content add NODE --type Goal", "Workers write proposals", "--challenges",
                 "planning argument link", "planning nodes submit NODE"):
        assert term in text
    assert "Plain-English glosses are ours" in text
    assert "[<reference id>:<start>-<end>]" in text
    assert "does this sentence make a claim not fully supported by an included user or document reference" in text
    assert "right GSN type" in text
    assert "planning references search" in text
    assert "planning references supersede OLD NEW --project ID" in text
    assert "no new node can be added while a node of the project is in draft or any review is pending or failed" in text
    assert "the claim and its references don't line up. Neither side is assumed right" in text


@pytest.mark.parametrize("name", ["Planner", "Dev manager", "Worker"])
def test_guidance_says_how_to_capture_and_cite_evidence_of_our_own_work(catalog, name):
    """Roadmap step 11 (build log #153): system-captured evidence, agent text backs only "agent said X"."""
    text = ruleset.compose_prompt_text(catalog, ruleset.new_ruleset(catalog, catalog.find_preset(name)))
    for term in ("planning evidence run [--dir REPO] -- COMMAND", "planning evidence commit",
                 "planning evidence file PATH", "planning evidence agent-text AGENT NUMBER",
                 "quote them rather than paraphrase", "Only 'agent said X'",
                 "nothing updates when the code changes later",
                 "Never cite text you wrote yourself", "Yes, captured evidence OK",            # build log #154
                 "a Solution names the evidence item; the result is the Goal above it"):       # build log #155
        assert term in text, term


def test_session_injections_are_the_repo_file_as_is():
    assert (SHIPPED_DATA_FOLDER / "session-injections.json").read_bytes() == \
        (REPO_ROOT / "agent_instruction_injections.json").read_bytes()
