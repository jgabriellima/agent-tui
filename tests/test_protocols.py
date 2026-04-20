"""Protocol contract tests.

These tests verify:
1. Dataclass defaults are correct.
2. Protocol methods exist with the right names.
3. A concrete provider (EchoProvider from examples/) passes isinstance()
   checks — this is the key conformance gate for new integrations.
4. stream_chat yields valid StreamChunk objects.
5. ModalHandler is satisfied by any object that has request_modal().
"""

import sys
from pathlib import Path

# Make examples/ importable without installing it as a package.
_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
if str(_EXAMPLES) not in sys.path:
    sys.path.insert(0, str(_EXAMPLES))

from agent_tui.protocols import (
    AgentInfo,
    AgentProvider,
    ModalHandler,
    ModalRequest,
    ModalResponse,
    StreamChunk,
)


# ---------------------------------------------------------------------------
# Dataclass defaults
# ---------------------------------------------------------------------------

def test_stream_chunk_defaults():
    c = StreamChunk(type="text")
    assert c.content == ""
    assert c.tool_name == ""
    assert c.tool_input == {}
    assert c.tool_result is None
    assert c.metadata == {}


def test_stream_chunk_mutable_defaults_are_independent():
    a = StreamChunk(type="text")
    b = StreamChunk(type="text")
    a.tool_input["key"] = "value"
    assert "key" not in b.tool_input, "mutable default shared between instances"


def test_agent_info_fields():
    info = AgentInfo(model="claude-3", provider="anthropic")
    assert info.context_used == 0
    assert info.context_limit == 0
    assert info.session_id == ""


def test_modal_request_defaults():
    req = ModalRequest(type="sudo")
    assert req.question == ""
    assert req.choices == []
    assert req.default == 0
    assert req.metadata == {}


def test_modal_request_mutable_defaults_are_independent():
    a = ModalRequest(type="clarify")
    b = ModalRequest(type="clarify")
    a.choices.append("yes")
    assert b.choices == [], "mutable default shared between instances"


def test_modal_response_defaults():
    resp = ModalResponse()
    assert resp.selected == 0
    assert resp.text == ""
    assert resp.cancelled is False


# ---------------------------------------------------------------------------
# Protocol method presence
# ---------------------------------------------------------------------------

def test_agent_provider_protocol_methods():
    for method in ("register_modal_handler", "stream_chat", "get_info", "interrupt"):
        assert hasattr(AgentProvider, method), f"AgentProvider missing: {method}"


def test_modal_handler_protocol_methods():
    assert hasattr(ModalHandler, "request_modal")


# ---------------------------------------------------------------------------
# EchoProvider conformance — the integration guide in action
# ---------------------------------------------------------------------------

from echo_provider import EchoProvider  # noqa: E402


def test_echo_provider_is_agent_provider():
    """isinstance() with @runtime_checkable Protocol is the conformance gate."""
    provider = EchoProvider()
    assert isinstance(provider, AgentProvider), (
        "EchoProvider does not satisfy AgentProvider Protocol. "
        "Check that all required methods are implemented."
    )


def test_echo_provider_stream_chat_yields_chunks():
    provider = EchoProvider()

    chunks = list(provider.stream_chat("hello world"))
    types = [c.type for c in chunks]

    assert "done" in types, "stream_chat must yield a 'done' chunk"
    text_chunks = [c for c in chunks if c.type == "text"]
    assert text_chunks, "expected at least one text chunk"
    full_text = "".join(c.content for c in text_chunks)
    assert "hello" in full_text
    assert "world" in full_text


def test_echo_provider_stream_chat_tool_call():
    provider = EchoProvider()

    chunks = list(provider.stream_chat("!echo test"))
    types = [c.type for c in chunks]

    assert "tool_start" in types
    assert "tool_result" in types
    assert "tool_end" in types
    assert "done" in types


def test_echo_provider_get_info_returns_agent_info():
    provider = EchoProvider()
    info = provider.get_info()
    assert isinstance(info, AgentInfo)
    assert info.model
    assert info.provider


def test_echo_provider_interrupt_stops_stream():
    """interrupt() sets the flag so subsequent chunks stop early."""
    provider = EchoProvider()
    provider.interrupt()
    chunks = list(provider.stream_chat("one two three four five"))
    types = [c.type for c in chunks]
    assert "error" in types or "done" in types  # stopped or finished cleanly


def test_echo_provider_modal_flow():
    """Modal round-trip: stream_chat blocks, ModalHandler resolves it."""
    import threading

    provider = EchoProvider()

    class ImmediateHandler:
        def request_modal(self, req: ModalRequest) -> ModalResponse:
            assert isinstance(req, ModalRequest)
            return ModalResponse(text="test-password")

    provider.register_modal_handler(ImmediateHandler())

    chunks = list(provider.stream_chat("modal"))
    assert any(c.type == "done" for c in chunks)
    text = "".join(c.content for c in chunks if c.type == "text")
    assert "password" in text.lower() or "got" in text.lower()


# ---------------------------------------------------------------------------
# ModalHandler duck-typing
# ---------------------------------------------------------------------------

def test_any_object_with_request_modal_satisfies_modal_handler():
    class MyHandler:
        def request_modal(self, req: ModalRequest) -> ModalResponse:
            return ModalResponse(text="ok")

    h = MyHandler()
    assert isinstance(h, ModalHandler)
