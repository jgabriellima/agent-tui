"""EchoProvider — minimal AgentProvider for smoke-testing agent-tui.

Run with the real TUI:
    cd ~/workspaces/jambu/agent-tui
    uv run python examples/echo_provider.py

    # or pick a skin:
    uv run python examples/echo_provider.py ares
    uv run python examples/echo_provider.py slate

What it does:
- Echoes each word of the user message back as streamed text chunks
- Simulates tool calls on messages that start with "!"
- Demonstrates the full modal flow: type "modal" to trigger a sudo prompt

Integration guide
-----------------
Implement AgentProvider in your own project the same way this class does:

    from agent_tui import AgentTUI
    from agent_tui.protocols import (
        AgentProvider, AgentInfo, ModalHandler,
        ModalRequest, ModalResponse, StreamChunk,
    )

    class MyProvider:
        def register_modal_handler(self, handler: ModalHandler) -> None: ...
        def stream_chat(self, message, images=None) -> Iterator[StreamChunk]: ...
        def get_info(self) -> AgentInfo: ...
        def interrupt(self) -> None: ...

    AgentTUI(provider=MyProvider(), skin="default").run()
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Iterator

# Allow running from the repo root without installing.
_HERE = Path(__file__).resolve().parent.parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from agent_tui import AgentTUI
from agent_tui.protocols import (
    AgentInfo,
    AgentProvider,
    ModalHandler,
    ModalRequest,
    ModalResponse,
    StreamChunk,
)


class EchoProvider:
    """Reference implementation of AgentProvider.

    Copy this class into your project and replace each method body.
    """

    def __init__(self) -> None:
        self._handler: ModalHandler | None = None
        self._interrupted = False
        self._turn = 0

    # ------------------------------------------------------------------
    # AgentProvider interface — the only 4 methods you must implement
    # ------------------------------------------------------------------

    def register_modal_handler(self, handler: ModalHandler) -> None:
        """Store the TUI's modal handler for use during stream_chat."""
        self._handler = handler

    def stream_chat(
        self,
        message: str,
        images: list[str] | None = None,
    ) -> Iterator[StreamChunk]:
        """Process a user message and yield StreamChunk objects.

        Yield chunks as they become available — the TUI renders each one
        as it arrives. End every turn with StreamChunk(type="done").
        """
        self._interrupted = False
        self._turn += 1

        # --- demo: trigger a sudo modal from inside stream_chat ---
        if message.strip().lower() == "modal":
            yield StreamChunk(type="text", content="Requesting sudo password…\n")
            if self._handler:
                resp = self._handler.request_modal(
                    ModalRequest(type="sudo", question="Enter demo password (anything works):")
                )
                if resp.cancelled:
                    yield StreamChunk(type="text", content="Modal cancelled.\n")
                else:
                    yield StreamChunk(
                        type="text",
                        content=f"Got password ({len(resp.text)} chars). ✓\n",
                    )
            yield StreamChunk(type="done")
            return

        # --- demo: trigger an approval modal ---
        if message.strip().lower() == "approve":
            yield StreamChunk(type="text", content="Requesting approval…\n")
            if self._handler:
                resp = self._handler.request_modal(
                    ModalRequest(
                        type="approval",
                        question="Allow running: rm -rf /tmp/test?",
                        choices=["once", "session", "always", "deny"],
                        default=3,
                    )
                )
                choice = ["once", "session", "always", "deny"][resp.selected] if not resp.cancelled else "cancelled"
                yield StreamChunk(type="text", content=f"Approval: {choice}\n")
            yield StreamChunk(type="done")
            return

        # --- demo: trigger a clarify modal ---
        if message.strip().lower() == "clarify":
            yield StreamChunk(type="text", content="Agent needs clarification…\n")
            if self._handler:
                resp = self._handler.request_modal(
                    ModalRequest(
                        type="clarify",
                        question="Which format do you prefer?",
                        choices=["JSON", "YAML", "TOML"],
                        default=0,
                    )
                )
                formats = ["JSON", "YAML", "TOML"]
                picked = formats[resp.selected] if not resp.cancelled and resp.selected < 3 else "none"
                yield StreamChunk(type="text", content=f"You chose: {picked}\n")
            yield StreamChunk(type="done")
            return

        # --- demo: simulate a tool call ---
        if message.strip().startswith("!"):
            cmd = message.strip()[1:].strip() or "echo hello"
            yield StreamChunk(
                type="tool_start",
                tool_name="terminal",
                tool_input={"command": cmd},
            )
            time.sleep(0.4)  # simulate execution time
            yield StreamChunk(
                type="tool_result",
                tool_name="terminal",
                tool_result=f"$ {cmd}\noutput of '{cmd}'\nexit code: 0",
            )
            yield StreamChunk(type="tool_end", tool_name="terminal")
            yield StreamChunk(type="done")
            return

        # --- default: echo words back with simulated streaming latency ---
        preamble = f"[turn {self._turn}] Echo: "
        yield StreamChunk(type="text", content=preamble)
        for word in message.split():
            if self._interrupted:
                yield StreamChunk(type="error", content="\n[interrupted]\n")
                yield StreamChunk(type="done")
                return
            yield StreamChunk(type="text", content=word + " ")
            time.sleep(0.06)
        yield StreamChunk(type="text", content="\n")
        yield StreamChunk(type="done")

    def get_info(self) -> AgentInfo:
        """Return current agent info for the status bar."""
        return AgentInfo(
            model="echo-1.0",
            provider="local",
            context_used=self._turn * 120,
            context_limit=128_000,
            session_id="echo-demo",
        )

    def interrupt(self) -> None:
        """Signal the running stream_chat to stop early."""
        self._interrupted = True


if __name__ == "__main__":
    skin = sys.argv[1] if len(sys.argv) > 1 else "default"
    AgentTUI(provider=EchoProvider(), skin=skin).run()
