"""EchoProvider — mock harness for agent-tui smoke testing and development.

Run:
    cd ~/workspaces/jambu/agent-tui
    uv run python examples/echo_provider.py          # default skin
    uv run python examples/echo_provider.py ares     # ares skin
    uv run python examples/echo_provider.py slate    # slate skin

Available demo commands (type in the TUI):
    hello / hi          natural first-turn greeting + help
    think <topic>       reasoning chunks → streamed response
    tools               multi-step tool call sequence
    search <query>      simulates a web search tool
    error               simulates an agent error
    long                long streaming response (good for testing scroll)
    modal               sudo password prompt modal
    approve             dangerous command approval modal
    clarify             clarifying question modal (choice list)
    secret              secret/API key capture modal
    !<cmd>              simulates running a shell command
    /history            show conversation history
    /clear              clear conversation history
    /info               show mock agent info
    anything else       context-aware echo response
"""

from __future__ import annotations

import random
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
    ModalRequest,
    ModalResponse,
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
# Mock agent personas
# ---------------------------------------------------------------------------

_ARES_QUIPS = [
    "Strategy confirmed. Executing.",
    "Field analysis complete.",
    "Objective achieved with minimal resistance.",
    "Intelligence gathered. Reporting.",
    "Tactical assessment: favorable.",
    "The battlefield yields its secrets.",
]

_THINKING_VERBS = [
    "Analyzing battlefield…",
    "Consulting the war room…",
    "Sharpening the blade…",
    "Surveying the field…",
    "Marshaling resources…",
]


# ---------------------------------------------------------------------------
# EchoProvider
# ---------------------------------------------------------------------------

class EchoProvider:
    """Mock AgentProvider — full contract, realistic harness.

    Demonstrates every StreamChunk type and every ModalRequest type.
    Acts as the integration guide reference implementation.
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

        # Demo scenarios
        elif msg_lower in ("hello", "hi", "hey", "ola", "olá"):
            yield from self._scenario_greeting()
        elif msg_lower.startswith("think"):
            topic = msg[5:].strip() or "the nature of this TUI"
            yield from self._scenario_think(topic)
        elif msg_lower == "tools":
            yield from self._scenario_tools()
        elif msg_lower.startswith("search "):
            query = msg[7:].strip()
            yield from self._scenario_search(query)
        elif msg_lower == "error":
            yield from self._scenario_error()
        elif msg_lower == "long":
            yield from self._scenario_long()
        elif msg_lower == "modal":
            yield from self._scenario_modal_sudo()
        elif msg_lower == "approve":
            yield from self._scenario_modal_approval()
        elif msg_lower == "clarify":
            yield from self._scenario_modal_clarify()
        elif msg_lower == "secret":
            yield from self._scenario_modal_secret()
        elif msg_lower.startswith("!"):
            cmd = msg[1:].strip() or "echo hello"
            yield from self._scenario_shell(cmd)

        # Fallback: context-aware echo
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

    # ------------------------------------------------------------------
    # Demo scenarios
    # ------------------------------------------------------------------

    def _scenario_greeting(self) -> Iterator[StreamChunk]:
        yield from _stream(
            "Hello, warrior. I am the mock Ares Agent — a harness for testing the agent-tui protocol.\n"
        )
        time.sleep(0.1)
        yield StreamChunk(type="text", content="\nAvailable demo commands:\n")
        commands = [
            ("think <topic>", "reasoning chunks → streamed response"),
            ("tools",         "multi-step tool call sequence"),
            ("search <q>",   "simulated web search"),
            ("error",        "error chunk handling"),
            ("long",         "long response (scroll test)"),
            ("modal",        "sudo password modal"),
            ("approve",      "command approval modal"),
            ("clarify",      "choice selection modal"),
            ("secret",       "API key capture modal"),
            ("!<cmd>",       "simulated shell command"),
            ("/history",     "show conversation log"),
            ("/info",        "show agent info"),
        ]
        for cmd, desc in commands:
            yield StreamChunk(type="text", content=f"  {cmd:<18} {desc}\n")
            time.sleep(0.02)
        yield StreamChunk(type="done")

    def _scenario_think(self, topic: str) -> Iterator[StreamChunk]:
        thinking = [
            f"Topic received: '{topic}'",
            f"Retrieving relevant knowledge…",
            f"Cross-referencing with context ({self._turn} turns so far)…",
            f"Formulating response…",
        ]
        yield from _think(thinking)
        time.sleep(0.2)

        quip = random.choice(_ARES_QUIPS)
        response = (
            f"After careful deliberation on '{topic}': {quip} "
            f"The analysis spans {len(topic.split())} key concept(s) across {self._turn} turn(s) of context. "
            f"Confidence: high."
        )
        yield from _stream(response, delay=0.05)
        yield StreamChunk(type="done")

    def _scenario_tools(self) -> Iterator[StreamChunk]:
        yield from _stream("Initiating multi-tool sequence. Stand by.\n", delay=0.03)

        # Tool 1
        yield StreamChunk(
            type="tool_start",
            tool_name="read_file",
            tool_input={"path": "/etc/hostname"},
        )
        time.sleep(0.5)
        yield StreamChunk(
            type="tool_result",
            tool_name="read_file",
            tool_result="agent-tui-demo\n",
        )
        yield StreamChunk(type="tool_end", tool_name="read_file")

        if self._interrupted:
            yield StreamChunk(type="error", content="\n[interrupted]\n")
            yield StreamChunk(type="done")
            return

        yield from _stream("Hostname retrieved. Proceeding to system check.\n", delay=0.03)

        # Tool 2
        yield StreamChunk(
            type="tool_start",
            tool_name="terminal",
            tool_input={"command": "uname -sr"},
        )
        time.sleep(0.4)
        yield StreamChunk(
            type="tool_result",
            tool_name="terminal",
            tool_result="Linux 6.8.0-generic\n",
        )
        yield StreamChunk(type="tool_end", tool_name="terminal")

        yield from _stream("System check complete. All nominal.\n", delay=0.03)

        # Tool 3 — web search
        yield StreamChunk(
            type="tool_start",
            tool_name="web_search",
            tool_input={"query": "agent-tui latest version"},
        )
        time.sleep(0.6)
        yield StreamChunk(
            type="tool_result",
            tool_name="web_search",
            tool_result=(
                "Result 1: agent-tui v0.1.0 released 2026-04-19\n"
                "Result 2: GitHub: jambu/agent-tui — standalone TUI for AI agents\n"
                "Result 3: Docs: Integration guide available at docs/integration-guide.md\n"
            ),
        )
        yield StreamChunk(type="tool_end", tool_name="web_search")

        yield from _stream(
            "Three-tool sequence complete. System is healthy, running Linux 6.8, "
            "and agent-tui v0.1.0 is the latest release.",
            delay=0.05,
        )
        yield StreamChunk(type="done")

    def _scenario_search(self, query: str) -> Iterator[StreamChunk]:
        yield from _think([f"Searching for: '{query}'…", "Ranking results…"])

        yield StreamChunk(
            type="tool_start",
            tool_name="web_search",
            tool_input={"query": query, "max_results": 3},
        )
        time.sleep(0.7)
        results = (
            f"[1] Mock result for '{query}' — highly relevant (0.97)\n"
            f"[2] Secondary source on '{query}' — relevant (0.84)\n"
            f"[3] Background context for '{query}' — somewhat relevant (0.71)\n"
        )
        yield StreamChunk(type="tool_result", tool_name="web_search", tool_result=results)
        yield StreamChunk(type="tool_end", tool_name="web_search")

        yield from _stream(
            f"Search complete. Found 3 results for '{query}'. "
            f"The top result is highly relevant with a score of 0.97.",
            delay=0.05,
        )
        yield StreamChunk(type="done")

    def _scenario_error(self) -> Iterator[StreamChunk]:
        yield from _stream("Attempting a risky operation…\n", delay=0.04)
        time.sleep(0.4)
        yield StreamChunk(
            type="tool_start",
            tool_name="terminal",
            tool_input={"command": "cat /root/secret.txt"},
        )
        time.sleep(0.5)
        yield StreamChunk(
            type="error",
            content="PermissionError: [Errno 13] Permission denied: '/root/secret.txt'\n",
        )
        yield from _stream(
            "The operation failed with a permission error. "
            "This demonstrates how error chunks are rendered in the TUI.",
            delay=0.05,
        )
        yield StreamChunk(type="done")

    def _scenario_long(self) -> Iterator[StreamChunk]:
        yield from _think(["Generating a long response for scroll testing…"])
        yield from _stream("Here is a long streaming response to test scroll behaviour:\n\n", delay=0.02)
        paragraphs = [
            "The agent-tui package provides a clean Protocol-based interface between any terminal UI and any AI agent backend. By implementing just four methods — register_modal_handler, stream_chat, get_info, and interrupt — any project can gain a full-featured TUI.",
            "The TUI uses prompt_toolkit's full_screen=False mode combined with patch_stdout(), which is the same architecture used by the hermes-agent CLI. This means all rich output flows naturally above the fixed input and status bar at the bottom of the terminal.",
            "Skins are YAML files that define colors, spinner faces, branding strings, and tool emojis. Nine built-in skins are included: default, ares, mono, slate, daylight, warm-lightmode, poseidon, sisyphus, and charizard. Users can add their own skins at ~/.agent-tui/skins/.",
            "Modal interactions — sudo passwords, approval prompts, clarifying questions, and secret capture — all flow through the ModalHandler protocol. The TUI implements ModalHandler and passes itself to the provider via register_modal_handler. When the provider needs user input, it calls request_modal(), which blocks the worker thread and shows the appropriate widget.",
            "The EchoProvider in examples/echo_provider.py is the canonical reference implementation. Run it with any skin name as an argument: python examples/echo_provider.py ares. All demo scenarios are available as typed commands within the TUI itself.",
        ]
        for i, para in enumerate(paragraphs, 1):
            yield StreamChunk(type="text", content=f"[{i}] {para}\n\n")
            for _ in range(len(para.split())):
                if self._interrupted:
                    yield StreamChunk(type="error", content="\n[interrupted]\n")
                    yield StreamChunk(type="done")
                    return
            time.sleep(0.15)
        yield StreamChunk(type="text", content=f"— End of long response ({sum(len(p.split()) for p in paragraphs)} words) —\n")
        yield StreamChunk(type="done")

    def _scenario_shell(self, cmd: str) -> Iterator[StreamChunk]:
        yield StreamChunk(
            type="tool_start",
            tool_name="terminal",
            tool_input={"command": cmd},
        )
        time.sleep(0.3 + len(cmd) * 0.01)
        output = (
            f"$ {cmd}\n"
            f"[mock output for: {cmd}]\n"
            f"exit code: 0\n"
        )
        yield StreamChunk(type="tool_result", tool_name="terminal", tool_result=output)
        yield StreamChunk(type="tool_end", tool_name="terminal")
        yield from _stream(f"Command `{cmd}` completed successfully.", delay=0.04)
        yield StreamChunk(type="done")

    def _scenario_modal_sudo(self) -> Iterator[StreamChunk]:
        yield from _stream("A privileged operation requires your password.\n", delay=0.04)
        if self._handler:
            resp = self._handler.request_modal(
                ModalRequest(type="sudo", question="Enter sudo password to proceed (demo — nothing is stored):")
            )
            if resp.cancelled or not resp.text:
                yield StreamChunk(type="text", content="Password entry cancelled. Operation aborted.\n")
            else:
                yield StreamChunk(
                    type="text",
                    content=f"Password received ({len(resp.text)} chars). Proceeding with elevated privileges… ✓\n",
                )
        yield StreamChunk(type="done")

    def _scenario_modal_approval(self) -> Iterator[StreamChunk]:
        yield from _stream("This action requires explicit approval.\n", delay=0.04)
        if self._handler:
            resp = self._handler.request_modal(
                ModalRequest(
                    type="approval",
                    question="Allow running: rm -rf /tmp/agent-tui-demo?",
                    choices=["once", "session", "always", "deny"],
                    default=3,
                )
            )
            labels = ["once", "session", "always", "deny"]
            if resp.cancelled:
                choice = "cancelled"
            else:
                choice = labels[resp.selected] if 0 <= resp.selected < len(labels) else "deny"
            yield StreamChunk(type="text", content=f"Approval decision: [{choice}]\n")
            if choice in ("once", "session", "always"):
                yield from _stream("Proceeding with operation.", delay=0.05)
            else:
                yield from _stream("Operation denied. Standing down.", delay=0.05)
        yield StreamChunk(type="done")

    def _scenario_modal_clarify(self) -> Iterator[StreamChunk]:
        yield from _stream("Before proceeding, I need some clarification.\n", delay=0.04)
        if self._handler:
            resp = self._handler.request_modal(
                ModalRequest(
                    type="clarify",
                    question="Which output format should I use?",
                    choices=["JSON", "YAML", "Markdown", "Plain text"],
                    default=0,
                )
            )
            formats = ["JSON", "YAML", "Markdown", "Plain text"]
            if resp.cancelled:
                fmt = "the default format"
            else:
                fmt = formats[resp.selected] if 0 <= resp.selected < len(formats) else formats[0]
            yield from _stream(f"Understood. I'll output in {fmt} format going forward.", delay=0.05)
        yield StreamChunk(type="done")

    def _scenario_modal_secret(self) -> Iterator[StreamChunk]:
        yield from _stream("This operation requires an API key.\n", delay=0.04)
        if self._handler:
            resp = self._handler.request_modal(
                ModalRequest(
                    type="secret",
                    question="Enter your API key (demo — value is discarded immediately):",
                    metadata={"var_name": "DEMO_API_KEY"},
                )
            )
            if resp.cancelled or not resp.text:
                yield StreamChunk(type="text", content="Secret entry skipped.\n")
            else:
                masked = resp.text[:2] + "•" * (len(resp.text) - 2)
                yield StreamChunk(type="text", content=f"Key received: {masked}\n")
                yield from _stream("API key captured and discarded (this is a demo).", delay=0.05)
        yield StreamChunk(type="done")

    def _scenario_default(self, message: str) -> Iterator[StreamChunk]:
        n = self._turn
        ctx_msgs = len(self._history)

        if n == 1:
            # First turn hint
            yield from _stream(
                f"Received: '{message}'. "
                f"I'm the mock Ares harness. Type 'hello' for a full command list, "
                f"or try 'think', 'tools', 'modal', '!ls', etc.",
                delay=0.05,
            )
        else:
            yield from _think([
                random.choice(_THINKING_VERBS),
                f"Context: {ctx_msgs} messages in history…",
            ], delay=0.12)

            quip = random.choice(_ARES_QUIPS)
            response = (
                f"[Turn {n}] {quip} "
                f"Your message had {len(message.split())} word(s). "
                f"We've exchanged {ctx_msgs} messages so far."
            )
            yield from _stream(response, delay=0.05)

        yield StreamChunk(type="done")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    skin = sys.argv[1] if len(sys.argv) > 1 else "ares"
    AgentTUI(provider=EchoProvider(), skin=skin).run()
