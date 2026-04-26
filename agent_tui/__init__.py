"""agent-tui: standalone terminal UI for AI agents.

Quick start:
    from agent_tui import AgentTUI
    from my_project.adapter import MyProvider

    AgentTUI(provider=MyProvider(), skin="default").run()
"""
from agent_tui.app import AgentTUI
from agent_tui.protocols import (
    AgentInfo,
    AgentProvider,
    ModalHandler,
    ModalRequest,
    ModalResponse,
    SlashCommand,
    StreamChunk,
)
from agent_tui.skins.engine import SkinConfig, load_skin, list_skins

__version__ = "0.1.0"
__release_date__ = "2026.4.19"

__all__ = [
    "AgentTUI",
    # Protocols
    "AgentProvider",
    "ModalHandler",
    "StreamChunk",
    "AgentInfo",
    "ModalRequest",
    "ModalResponse",
    "SlashCommand",
    # Skins
    "SkinConfig",
    "load_skin",
    "list_skins",
]
