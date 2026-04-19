"""TUIState — single mutable state object owned by AgentTUI.

All prompt_toolkit widgets read from TUIState. Only AgentTUI writes to it.
"""
from __future__ import annotations

import queue
from dataclasses import dataclass, field
from typing import Optional

from agent_tui.protocols import AgentInfo, ModalRequest


@dataclass
class TUIState:
    """All mutable state for the running TUI session."""

    # Agent lifecycle
    agent_running: bool = False
    agent_info: Optional[AgentInfo] = None

    # Modal interaction (None = no modal active)
    modal_state: Optional[ModalRequest] = None
    modal_response_queue: Optional[queue.Queue] = field(default=None)

    # Event loop control
    should_exit: bool = False

    # Voice mode
    voice_mode: bool = False
    voice_recording: bool = False

    # Streaming display buffer
    stream_buf: str = ""

    # Input queues
    pending_input: queue.Queue = field(default_factory=queue.Queue)
    interrupt_queue: queue.Queue = field(default_factory=queue.Queue)
