"""A cited user exchange shows the agent's text before it and the user's own words apart (live probe 2026-12-01:
a message typed mid-turn failed review because the reviewer read the user's words as the planner's text)."""
from planning_system.local_client.review_mode.review_turns import reference_block
from planning_system.local_client.review_mode.types import ResolvedCitation

AGENT_TEXT = "I'll replace Sn9 and submit node 1.\n[tool_result] error: Invalid"
USER_WORDS = "Change of plan: fix failures briefly or leave them."


def exchange_block():
    return reference_block(0, ResolvedCitation.from_json({
        "citation": "[ref-1:3-3]", "origin": "user_exchange", "quoted_text": USER_WORDS,
        "pre_text": AGENT_TEXT, "full_text": USER_WORDS, "provenance": "The user's own message."}))


def test_the_agent_text_appears_once_and_is_closed_before_the_user_words():
    block = exchange_block()
    assert block.count("[tool_result] error: Invalid") == 1
    end_of_agent_text = block.index("END OF PRE-INPUT CONTEXT")
    assert block.index("[tool_result] error: Invalid") < end_of_agent_text < block.index(USER_WORDS)


def test_every_copy_of_the_user_words_sits_under_a_header_that_says_they_are_the_users():
    lines = exchange_block().splitlines()
    for at, line in enumerate(lines):
        if line == USER_WORDS:
            assert "the user's own words" in lines[at - 1]
