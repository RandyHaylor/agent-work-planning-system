"""Build log #78: a user-exchange citation must cover exactly the user's own lines. Agents cited `[ref:1-1]` by habit;
with pre-text (the agent's text before the reply) line 1 is the tail of the agent's text, so the maze test's planner
cited "t." as the user's approval. The server now returns the citation of the user's lines."""
import pytest

from planning_system.server.domain.references import user_exchange_text, user_message_lines
from planning_system.server.domain.references.fakes import FakeReferenceLibrary


@pytest.mark.parametrize("pre_text, message, expected", [
    ("", "yes", (1, 1)),
    ("Shall vendors go on even floors?", "yes", (2, 2)),
    ("line one\nline two\nt.", "approve both", (4, 4)),
    ("ends with a newline\n", "ok", (3, 3)),
    ("question?", "first line\nsecond line", (2, 3)),
])
def test_user_message_lines(pre_text, message, expected):
    assert user_message_lines(pre_text, message) == expected
    start, end = expected
    lines = user_exchange_text(pre_text, message).splitlines()
    assert "\n".join(lines[start - 1:end]) == message


def test_route_returns_a_citation_that_renders_to_the_users_words():
    from planning_system.api_client import ClientSettings
    from planning_system.api_client.fakes import FakePlanningApiClient, FakePlanningServer
    server = FakePlanningServer()
    quote = FakePlanningApiClient(ClientSettings("https://x", None, server.issue_token("quote_client", None, None,
                                                                                       "q")), transport=server.transport())
    result = quote.store_user_exchange("s-1", "approve both", "...the agent's long reply ends with\nt.", "2026-11-30T17:00:01+00:00")
    assert result["citation"] == f"[{result['reference_id']}:3-3]"


def test_real_library_layout_matches_the_citation():
    refs = FakeReferenceLibrary()
    pre, message = "agent text\nmore agent text\nt.", "approve both"
    ref = refs.store_user_exchange("s-1", message, pre, "2026-11-30T17:00:02+00:00")
    start, end = user_message_lines(pre, message)
    assert refs.read_lines(ref.id, start, end) == message
