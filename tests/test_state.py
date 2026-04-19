import queue
from agent_tui.state import TUIState
from agent_tui.protocols import AgentInfo, ModalRequest


def test_tui_state_defaults():
    state = TUIState()
    assert state.agent_running is False
    assert state.agent_info is None
    assert state.modal_state is None
    assert state.modal_response_queue is None
    assert state.should_exit is False
    assert state.voice_mode is False
    assert state.voice_recording is False
    assert state.stream_buf == ""


def test_tui_state_modal_roundtrip():
    state = TUIState()
    req = ModalRequest(type="sudo", question="Password?")
    state.modal_state = req
    state.modal_response_queue = queue.Queue()
    assert state.modal_state.type == "sudo"
    assert state.modal_state.question == "Password?"


def test_tui_state_agent_info():
    state = TUIState()
    state.agent_info = AgentInfo(model="claude-3", provider="anthropic",
                                  context_used=1000, context_limit=200000)
    assert state.agent_info.model == "claude-3"
    assert state.agent_info.context_used == 1000


def test_tui_state_queues_are_independent():
    """Each TUIState instance gets its own queues."""
    s1 = TUIState()
    s2 = TUIState()
    s1.pending_input.put("hello")
    assert s2.pending_input.empty()
