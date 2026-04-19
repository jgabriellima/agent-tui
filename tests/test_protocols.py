from typing import get_type_hints
from agent_tui.protocols import (
    StreamChunk,
    AgentInfo,
    ModalRequest,
    ModalResponse,
    ModalHandler,
    AgentProvider,
)


def test_stream_chunk_defaults():
    c = StreamChunk(type="text")
    assert c.content == ""
    assert c.tool_name == ""
    assert c.tool_input == {}
    assert c.metadata == {}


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


def test_modal_response_defaults():
    resp = ModalResponse()
    assert resp.selected == 0
    assert resp.text == ""
    assert resp.cancelled is False


def test_agent_provider_protocol_has_required_methods():
    assert hasattr(AgentProvider, "register_modal_handler")
    assert hasattr(AgentProvider, "stream_chat")
    assert hasattr(AgentProvider, "get_info")
    assert hasattr(AgentProvider, "interrupt")


def test_modal_handler_protocol_has_request_modal():
    assert hasattr(ModalHandler, "request_modal")
