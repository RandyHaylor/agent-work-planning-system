"""ReviewConversation adapters, one per way a backend can hold a session:
- ChatHistoryConversation: a ChatModelCall; the full message history is sent each turn (llama.cpp reuses its
  prompt cache for the shared prefix).
- ReviewWorkerConversation: the persistent `claude -p` reviewer session (the harness keeps the history).
- TranscriptReplayConversation: any one-shot ask (e.g. parked pi); earlier turns are replayed inside each prompt."""
from __future__ import annotations

from typing import Callable, Optional

from planning_system.model_calls import ChatMessage, ChatModelCall, ChatRequest, ModelCallFailed

from ...halt import ClientHalted
from ...review_worker import ReviewWorkerInterface
from ..review_conversation import ReviewConversation
from ..types import ReviewerUnavailable


class ChatHistoryConversation(ReviewConversation):

    def __init__(self, model_call: ChatModelCall, max_tokens: int):
        self._model_call, self._max_tokens = model_call, max_tokens
        self._messages: list[ChatMessage] = []

    def say(self, text: str, max_tokens: Optional[int] = None) -> str:
        self._messages.append(ChatMessage("user", text))
        request = ChatRequest(tuple(self._messages), json_output=True, max_tokens=max_tokens or self._max_tokens,
                              temperature=0.0)
        try:
            answer = self._model_call.chat(request).text
        except ModelCallFailed as error:
            raise ReviewerUnavailable(str(error)) from error
        self._messages.append(ChatMessage("assistant", answer))
        return answer

    def fresh(self) -> "ChatHistoryConversation":
        return ChatHistoryConversation(self._model_call, self._max_tokens)


class ReviewWorkerConversation(ReviewConversation):

    def __init__(self, review_worker: ReviewWorkerInterface):
        self._review_worker = review_worker

    def say(self, text: str, max_tokens: Optional[int] = None) -> str:
        try:
            return self._review_worker.ask(text)
        except ClientHalted:                 # `planning halt`: no more turns, no retry
            raise
        except Exception as error:           # any harness failure (timeout, dead process) = backend unavailable
            raise ReviewerUnavailable(f"claude reviewer failed: {error}") from error

    def fresh(self) -> "ReviewWorkerConversation":
        """A new `claude -p` session: none of the earlier reviews' turns (build log #144)."""
        self._review_worker.start_fresh_session()
        return ReviewWorkerConversation(self._review_worker)


class TranscriptReplayConversation(ReviewConversation):

    def __init__(self, ask: Callable[[str], str]):
        self._ask = ask
        self._turns: list[tuple[str, str]] = []

    def say(self, text: str, max_tokens: Optional[int] = None) -> str:
        answer = self._ask(self._prompt(text))
        self._turns.append((text, answer))
        return answer

    def fresh(self) -> "TranscriptReplayConversation":
        return TranscriptReplayConversation(self._ask)

    def _prompt(self, text: str) -> str:
        if not self._turns:
            return text
        earlier = "\n\n".join(f"YOU WERE TOLD:\n{told}\nYOU ANSWERED:\n{answered}" for told, answered in self._turns)
        return f"EARLIER IN THIS REVIEW:\n{earlier}\n\nNOW:\n{text}"
