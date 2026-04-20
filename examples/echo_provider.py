"""EchoProvider — minimal AgentProvider for smoke-testing agent-tui.

Run:
    cd ~/workspaces/jambu/agent-tui
    uv run python examples/echo_provider.py

What it does:
- Echoes each word of the user message back as streamed text chunks
- Simulates tool calls on messages that start with "!"
- Responds to "/info" with agent info metadata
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
        def run_event_loop(self) -> None: ...

    AgentTUI(provider=MyProvider(), skin="default").run()
"""

from __future__ import annotations

import sys
import threading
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
    # AgentProvider interface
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

        This is the hot path.  Yield chunks as they become available;
        the TUI renders each one as it arrives.
        """
        self._interrupted = False
        self._turn += 1

        # --- demo: trigger a modal from inside stream_chat ---
        if message.strip().lower() == "modal":
            yield StreamChunk(type="text", content="Requesting sudo...\n")
            if self._handler:
                resp = self._handler.request_modal(
                    ModalRequest(type="sudo", question="Enter demo password:")
                )
                if resp.cancelled:
                    yield StreamChunk(type="text", content="Modal cancelled.\n")
                else:
                    yield StreamChunk(
                        type="text",
                        content=f"Got password (len={len(resp.text)} chars).\n",
                    )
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
            time.sleep(0.3)  # simulate execution
            yield StreamChunk(
                type="tool_result",
                tool_name="terminal",
                tool_result=f"$ {cmd}\noutput of '{cmd}'\n",
            )
            yield StreamChunk(type="tool_end", tool_name="terminal")
            yield StreamChunk(type="done")
            return

        # --- default: echo words back with simulated latency ---
        preamble = f"[turn {self._turn}] Echo: "
        yield StreamChunk(type="text", content=preamble)
        for word in message.split():
            if self._interrupted:
                yield StreamChunk(type="error", content="\n[interrupted]\n")
                yield StreamChunk(type="done")
                return
            yield StreamChunk(type="text", content=word + " ")
            time.sleep(0.05)
        yield StreamChunk(type="text", content="\n")
        yield StreamChunk(type="done")

    def get_info(self) -> AgentInfo:
        """Return current agent info for the status bar."""
        return AgentInfo(
            model="echo-1.0",
            provider="local",
            context_used=self._turn * 100,
            context_limit=128_000,
            session_id="echo-session",
        )

    def interrupt(self) -> None:
        """Signal the running stream_chat to stop early."""
        self._interrupted = True

    def run_event_loop(self) -> None:
        """Phase 1: the provider drives the event loop.

        In a real integration (e.g. HermesProvider) this calls
        HermesCLI.run().  Here we start a simple prompt loop in a
        background thread that feeds messages to AgentTUI via stdin
        emulation — but for a real TUI integration the host's existing
        event loop goes here.

        Phase 2 note: once AgentTUI owns prompt_toolkit, this method
        is removed from the Protocol and you only implement the 4 core
        methods above.
        """
        # For the echo demo we let AgentTUI call stream_chat directly.
        # The simplest Phase-1 shim: just block forever so the TUI can
        # run in the foreground. A real provider would call its own
        # blocking run() here (e.g. cli.run()).
        #
        # Since AgentTUI is Phase-1 (delegates event loop here), and we
        # have no host event loop to delegate to, we raise so the caller
        # knows to use Phase-2 style instead.
        raise NotImplementedError(
            "EchoProvider has no host event loop. "
            "Use EchoProvider via the standalone runner below."
        )


def _run_standalone() -> None:
    """Phase-2 style runner: AgentTUI owns the interaction loop.

    Since AgentTUI Phase-1 delegates to provider.run_event_loop(), and
    EchoProvider has no real event loop to delegate to, we drive the
    interaction manually here to demonstrate the stream_chat + modal API
    without needing a full prompt_toolkit TUI.

    This is what a real integration test or CI smoke test looks like.
    """
    import readline  # noqa: F401 — enables arrow keys in input()

    provider = EchoProvider()

    # We act as the ModalHandler ourselves for this standalone runner.
    class StdinModalHandler:
        def request_modal(self, req: ModalRequest) -> ModalResponse:
            print(f"\n[MODAL:{req.type}] {req.question or 'Input required'}")
            if req.choices:
                for i, c in enumerate(req.choices):
                    marker = " (default)" if i == req.default else ""
                    print(f"  {i}: {c}{marker}")
                raw = input("Choice (Enter=default, q=cancel): ").strip()
                if raw.lower() == "q":
                    return ModalResponse(cancelled=True)
                try:
                    return ModalResponse(selected=int(raw) if raw else req.default)
                except ValueError:
                    return ModalResponse(selected=req.default)
            else:
                import getpass
                if req.type == "sudo":
                    val = getpass.getpass("Password (hidden): ")
                else:
                    val = input("Input: ").strip()
                if not val:
                    return ModalResponse(cancelled=True)
                return ModalResponse(text=val)

    provider.register_modal_handler(StdinModalHandler())

    print("agent-tui EchoProvider smoke test")
    print("Commands: 'modal' → sudo prompt, '!<cmd>' → tool call, Ctrl-C → quit")
    print("-" * 60)

    while True:
        try:
            msg = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        if not msg:
            continue
        if msg in ("q", "quit", "exit"):
            break

        sys.stdout.write("Agent: ")
        sys.stdout.flush()
        for chunk in provider.stream_chat(msg):
            if chunk.type == "text":
                sys.stdout.write(chunk.content)
                sys.stdout.flush()
            elif chunk.type == "tool_start":
                print(f"\n[tool:{chunk.tool_name}] {chunk.tool_input}")
            elif chunk.type == "tool_result":
                print(f"[result] {chunk.tool_result}", end="")
            elif chunk.type == "error":
                print(f"\n[error] {chunk.content}", end="")
            elif chunk.type == "done":
                print()


if __name__ == "__main__":
    _run_standalone()
