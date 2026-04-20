import queue
import threading
from unittest.mock import MagicMock

import pytest

from agent_tui.app import AgentTUI
from agent_tui.protocols import (
    AgentInfo,
    AgentProvider,
    ModalRequest,
    ModalResponse,
    StreamChunk,
)
from agent_tui.state import TUIState


class MockProvider:
    """Minimal AgentProvider for testing."""

    def __init__(self):
        self._handler = None
        self._interrupted = False

    def register_modal_handler(self, handler):
        self._handler = handler

    def stream_chat(self, message, images=None):
        yield StreamChunk(type="text", content="hello")
        yield StreamChunk(type="done")

    def get_info(self):
        return AgentInfo(model="mock-model", provider="mock")

    def interrupt(self):
        self._interrupted = True


def test_agent_tui_instantiates():
    provider = MockProvider()
    tui = AgentTUI(provider=provider, skin="default")
    assert tui._provider is provider
    assert tui._skin_name == "default"
    assert isinstance(tui._state, TUIState)


def test_agent_tui_default_skin():
    provider = MockProvider()
    tui = AgentTUI(provider=provider)
    assert tui._skin_name == "default"


def test_register_modal_handler_called_on_prepare():
    provider = MockProvider()
    tui = AgentTUI(provider=provider)
    tui._prepare()
    assert provider._handler is tui


def test_request_modal_returns_response():
    """request_modal blocks until a response is placed on the queue."""
    provider = MockProvider()
    tui = AgentTUI(provider=provider)
    tui._prepare()

    req = ModalRequest(type="sudo", question="Enter password:")

    def resolve_modal():
        import time
        time.sleep(0.05)
        tui._state.modal_response_queue.put(ModalResponse(text="s3cr3t"))

    t = threading.Thread(target=resolve_modal, daemon=True)
    t.start()

    resp = tui.request_modal(req)
    t.join(timeout=2)

    assert resp.text == "s3cr3t"
    assert resp.cancelled is False
    assert tui._state.modal_state is None


def test_request_modal_cancelled():
    provider = MockProvider()
    tui = AgentTUI(provider=provider)
    tui._prepare()

    req = ModalRequest(type="approval", choices=["yes", "no"])

    def cancel_modal():
        import time
        time.sleep(0.05)
        tui._state.modal_response_queue.put(ModalResponse(cancelled=True))

    t = threading.Thread(target=cancel_modal, daemon=True)
    t.start()

    resp = tui.request_modal(req)
    t.join(timeout=2)

    assert resp.cancelled is True


def test_run_delegates_to_provider_run_event_loop():
    """run() calls _prepare() then provider.run_event_loop() if available."""
    provider = MockProvider()
    run_called = []

    def mock_run_event_loop():
        run_called.append(True)

    provider.run_event_loop = mock_run_event_loop

    tui = AgentTUI(provider=provider, skin="default")
    tui.run()

    assert run_called == [True]
    assert provider._handler is tui  # _prepare() was called


def test_provider_without_run_event_loop_satisfies_protocol():
    """A provider with only 4 core methods satisfies AgentProvider (run_event_loop removed from Protocol)."""
    provider = MockProvider()
    assert isinstance(provider, AgentProvider)


def test_mock_provider_is_agent_provider():
    """MockProvider (4 methods) passes isinstance check."""
    assert isinstance(MockProvider(), AgentProvider)
