"""Typed interface contracts between agent-tui and any AgentProvider."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Literal, Protocol, runtime_checkable


@dataclass
class StreamChunk:
    """A single chunk yielded by AgentProvider.stream_chat()."""
    type: Literal["text", "tool_start", "tool_end", "tool_result",
                  "reasoning", "error", "done"]
    content: str = ""
    tool_name: str = ""
    tool_input: dict = field(default_factory=dict)
    tool_result: Any = None
    metadata: dict = field(default_factory=dict)


@dataclass
class AgentInfo:
    """Runtime information about the agent — displayed in the status bar."""
    model: str
    provider: str
    context_used: int = 0
    context_limit: int = 0
    session_id: str = ""


@dataclass
class ModalRequest:
    """A request from the agent for synchronous user input."""
    type: Literal["sudo", "approval", "secret", "clarify"]
    question: str = ""
    choices: list[str] = field(default_factory=list)
    default: int = 0
    metadata: dict = field(default_factory=dict)


@dataclass
class ModalResponse:
    """The user's answer to a ModalRequest."""
    selected: int = 0
    text: str = ""
    cancelled: bool = False


@runtime_checkable
class ModalHandler(Protocol):
    """Implemented by AgentTUI. Called by provider when it needs user input."""
    def request_modal(self, req: ModalRequest) -> ModalResponse: ...


@runtime_checkable
class AgentProvider(Protocol):
    """Implemented by the consuming project (e.g. HermesProvider)."""

    def register_modal_handler(self, handler: ModalHandler) -> None:
        """Called by AgentTUI.run() before the event loop starts."""
        ...

    def stream_chat(
        self,
        message: str,
        images: list[str] | None = None,
    ) -> Iterator[StreamChunk]:
        """Process a user message and yield response chunks."""
        ...

    def get_info(self) -> AgentInfo:
        """Return current agent runtime info for the status bar."""
        ...

    def interrupt(self) -> None:
        """Signal the agent to stop the current turn."""
        ...

    def run_event_loop(self) -> None:
        """Drive the TUI event loop (Phase 1).

        In Phase 1, the provider owns the event loop (e.g., by calling
        HermesCLI.run()). In Phase 2, this method will be removed from
        the Protocol once AgentTUI owns the event loop directly.
        """
        ...
