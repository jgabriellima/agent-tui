"""EchoProvider — mock harness for agent-tui demonstrating a complete agent turn.

Run:
    cd ~/workspaces/jambu/agent-tui
    uv run python examples/echo_provider.py          # default skin
    uv run python examples/echo_provider.py ares     # ares skin
    uv run python examples/echo_provider.py slate    # slate skin

Available commands (type in the TUI):
    hello / hi          greeting with available commands
    /echo               demo: complete agent turn with tool call
    /history            show conversation history
    /clear              clear conversation history
    /info               show mock agent info
    anything else       simple echo response

The /echo command demonstrates the full flow:
    1. User message received
    2. Agent thinks and calls a tool (weather lookup)
    3. Tool returns result
    4. Agent responds to user with the result
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Iterator

_HERE = Path(__file__).resolve().parent.parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from agent_tui import AgentTUI
from agent_tui.protocols import (
    AgentInfo,
    AgentProvider,
    ModalHandler,
    SlashCommand,
    StreamChunk,
)


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _stream(text: str, delay: float = 0.04) -> Iterator[StreamChunk]:
    """Yield text word by word with realistic streaming delay."""
    for word in text.split():
        yield StreamChunk(type="text", content=word + " ")
        time.sleep(delay)
    yield StreamChunk(type="text", content="\n")


def _think(lines: list[str], delay: float = 0.15) -> Iterator[StreamChunk]:
    """Yield reasoning chunks."""
    for line in lines:
        yield StreamChunk(type="reasoning", content=line)
        time.sleep(delay)


# ---------------------------------------------------------------------------
# EchoProvider
# ---------------------------------------------------------------------------

class EchoProvider:
    """Mock AgentProvider — demonstrates a complete agent turn with tool call.

    Shows the full flow: user message → agent → tool call → tool result → agent response.
    Implements slash commands with TUI autocompletion support.
    """

    def __init__(self) -> None:
        self._handler: ModalHandler | None = None
        self._interrupted: bool = False
        self._turn: int = 0
        self._history: list[tuple[str, str]] = []  # (role, content)
        self._model: str = "echo-ares-1.0"
        self._context_used: int = 0

    # ------------------------------------------------------------------
    # AgentProvider — the 4 required methods
    # ------------------------------------------------------------------

    def register_modal_handler(self, handler: ModalHandler) -> None:
        self._handler = handler

    def stream_chat(
        self,
        message: str,
        images: list[str] | None = None,
    ) -> Iterator[StreamChunk]:
        self._interrupted = False
        self._turn += 1
        self._history.append(("user", message))
        self._context_used += len(message.split()) * 4  # fake token count

        msg = message.strip()
        msg_lower = msg.lower()

        # Slash commands
        if msg_lower == "/history":
            yield from self._cmd_history()
        elif msg_lower == "/clear":
            yield from self._cmd_clear()
        elif msg_lower == "/info":
            yield from self._cmd_info()
        elif msg_lower == "/echo":
            yield from self._cmd_echo()

        # Greeting
        elif msg_lower in ("hello", "hi", "hey", "ola", "olá"):
            yield from self._scenario_greeting()

        # Fallback: simple echo
        else:
            yield from self._scenario_default(msg)

        self._history.append(("assistant", f"[turn {self._turn}]"))

    def get_info(self) -> AgentInfo:
        return AgentInfo(
            model=self._model,
            provider="mock/local",
            context_used=self._context_used,
            context_limit=128_000,
            session_id=f"harness-{id(self) & 0xFFFF:04x}",
        )

    def interrupt(self) -> None:
        self._interrupted = True

    def get_slash_commands(self) -> list[SlashCommand]:
        """Return available slash commands for TUI autocompletion."""
        return [
            SlashCommand("/history", "Show conversation history"),
            SlashCommand("/clear", "Clear conversation history"),
            SlashCommand("/info", "Show agent runtime info"),
        ]

    # ------------------------------------------------------------------
    # Slash commands
    # ------------------------------------------------------------------

    def _cmd_history(self) -> Iterator[StreamChunk]:
        if not self._history:
            yield StreamChunk(type="text", content="No history yet.\n")
            yield StreamChunk(type="done")
            return
        yield StreamChunk(type="text", content=f"Conversation history ({len(self._history)} messages):\n\n")
        for i, (role, content) in enumerate(self._history, 1):
            label = "You" if role == "user" else "Agent"
            preview = content[:80] + ("…" if len(content) > 80 else "")
            yield StreamChunk(type="text", content=f"  {i}. [{label}] {preview}\n")
        yield StreamChunk(type="done")

    def _cmd_clear(self) -> Iterator[StreamChunk]:
        self._history.clear()
        self._turn = 0
        self._context_used = 0
        yield StreamChunk(type="text", content="History cleared. Starting fresh.\n")
        yield StreamChunk(type="done")

    def _cmd_info(self) -> Iterator[StreamChunk]:
        info = self.get_info()
        yield StreamChunk(type="text", content=(
            f"Model:    {info.model}\n"
            f"Provider: {info.provider}\n"
            f"Context:  {info.context_used:,} / {info.context_limit:,} tokens\n"
            f"Session:  {info.session_id}\n"
            f"Turns:    {self._turn}\n"
        ))
        yield StreamChunk(type="done")

    def _cmd_echo(self) -> Iterator[StreamChunk]:
        """Demonstrate a complete agent turn with tool call flow.

        Flow:
        1. Agent receives user message
        2. Agent thinks and calls a tool (weather lookup)
        3. Tool returns result
        4. Agent responds to user with the result
        """
        # Step 1: Acknowledge the request
        yield StreamChunk(type="text", content="I'll check the weather for you. One moment...\n\n")
        time.sleep(0.3)

        # Step 2: Agent decides to call a tool
        yield StreamChunk(
            type="tool_start",
            tool_name="get_weather",
            tool_input={"location": "San Francisco, CA", "units": "celsius"},
        )
        time.sleep(0.5)

        # Step 3: Tool result (as formatted string for visibility)
        result_text = (
            "location: San Francisco, CA\n"
            "temperature: 18\n"
            "units: celsius\n"
            "condition: Partly cloudy\n"
            "humidity: 65"
        )
        yield StreamChunk(
            type="tool_result",
            tool_name="get_weather",
            tool_result=result_text,
        )
        yield StreamChunk(type="tool_end", tool_name="get_weather")
        time.sleep(0.2)

        # Step 4: Agent responds with the result
        yield StreamChunk(
            type="text",
            content=(
                "The weather in San Francisco is partly cloudy with a temperature of 18°C. "
                "Humidity is at 65%. Perfect weather for a walk!\n"
            ),
        )
        yield StreamChunk(type="done")

    # ------------------------------------------------------------------
    # Demo scenarios
    # ------------------------------------------------------------------

    def _scenario_greeting(self) -> Iterator[StreamChunk]:
        yield from _stream(
            "Hello! I am the EchoProvider — a mock agent for testing the agent-tui protocol.\n"
        )
        time.sleep(0.1)
        yield StreamChunk(type="text", content="\nAvailable commands:\n")
        commands = [
            ("/echo",      "demo: complete agent turn with tool call"),
            ("/history",   "show conversation log"),
            ("/clear",     "clear conversation history"),
            ("/info",      "show agent info"),
        ]
        for cmd, desc in commands:
            yield StreamChunk(type="text", content=f"  {cmd:<12} {desc}\n")
            time.sleep(0.02)
        yield StreamChunk(type="done")

    def _scenario_default(self, message: str) -> Iterator[StreamChunk]:
        """Simple echo fallback for unrecognized messages."""
        n = self._turn
        ctx_msgs = len(self._history)

        if n == 1:
            yield from _stream(
                f"Received: '{message}'. "
                f"I'm the EchoProvider. Type 'hello' for available commands or '/echo' to see a demo.",
                delay=0.05,
            )
        else:
            response = (
                f"[Turn {n}] Echo: '{message[:50]}{'...' if len(message) > 50 else ''}' "
                f"({len(message.split())} words, {ctx_msgs} messages in context)"
            )
            yield from _stream(response, delay=0.05)

        yield StreamChunk(type="done")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    skin = sys.argv[1] if len(sys.argv) > 1 else "ares"
    AgentTUI(provider=EchoProvider(), skin=skin).run()
