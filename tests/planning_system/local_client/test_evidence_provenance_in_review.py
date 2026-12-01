"""The reviewer sees one provenance line per reference, and the agent-text rule (roadmap step 11, build log #150).
User: "The reviewer sees one line built from those fields"; agent text backs "Only 'agent said X'"."""
from planning_system.local_client.review_mode import ReviewPacket
from planning_system.local_client.review_mode.review_turns import (AGENT_TEXT_RULE, bulk_turn, opening_turn,
                                                                   reference_block)
from planning_system.local_client.review_mode.types import ResolvedCitation

RUN_LINE = "Output of the command `npm test`, run by the local client for worker-7 ..."
AGENT_LINE = "Words of agent worker-7 (worker on node 7), recorded word for word ..."


def citation(origin, provenance, text="18 of 18 passing"):
    return {"citation": "[ref-1:1-1]", "origin": origin, "quoted_text": text, "provenance": provenance}


def packet(*citations, check="evidence"):
    return ReviewPacket.from_json({"review_id": "r1", "node_title": "maze tests", "node_context_summary": "s",
                                   "claim_text": "The worker's test run shows 18 of 18 passing.",
                                   "citations": list(citations), "element_id": "Sn1", "element_type": "Solution",
                                   "check": check})


def test_the_packet_reads_the_provenance_line():
    assert ResolvedCitation.from_json(citation("command_run", RUN_LINE)).provenance == RUN_LINE


def test_each_reference_block_shows_its_provenance_under_the_header():
    block = reference_block(0, ResolvedCitation.from_json(citation("command_run", RUN_LINE)))
    header, provenance = block.splitlines()[:2]
    assert "origin=command_run" in header
    assert provenance == f"PROVENANCE: {RUN_LINE}"


def test_a_reference_without_a_line_shows_none():
    assert "PROVENANCE" not in reference_block(0, ResolvedCitation.from_json(citation("document", "")))


def test_the_agent_text_rule_is_sent_only_when_agent_text_is_cited():
    with_agent = packet(citation("agent_text", AGENT_LINE, "All 18 tests pass."))
    without = packet(citation("command_run", RUN_LINE))
    for turn in (opening_turn, lambda p: bulk_turn(p, ["x"])):
        assert AGENT_TEXT_RULE in turn(with_agent)
        assert AGENT_TEXT_RULE not in turn(without)
    assert AGENT_TEXT_RULE in opening_turn(packet(citation("agent_text", AGENT_LINE), check="argument"))


def test_the_agent_text_rule_says_it_backs_only_that_the_agent_said_it():
    assert "said" in AGENT_TEXT_RULE and "never" in AGENT_TEXT_RULE
