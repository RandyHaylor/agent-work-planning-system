"""user_exchange_layout: how a synced user exchange is laid out as reference text, and which lines hold the user's
own words. The text is the agent's text before the reply (PRE-INPUT CONTEXT), a newline, then the user's message.
Build log #78: agents cited `[ref:1-1]` by habit, which only works when there is no pre-text; with pre-text, line 1
is the tail of the agent's text (the maze test cited "t." as the user's approval)."""
from __future__ import annotations


def user_exchange_text(pre_text: str, user_message: str) -> str:
    return f"{pre_text}\n{user_message}" if pre_text else user_message


def user_message_lines(pre_text: str, user_message: str) -> tuple[int, int]:
    """1-based inclusive line range of the user's message inside user_exchange_text(pre_text, user_message)."""
    before = len(f"{pre_text}\n".splitlines()) if pre_text else 0
    return before + 1, before + max(1, len(user_message.splitlines()))
