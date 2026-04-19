"""Path utilities for agent-tui home directory."""
import os
from pathlib import Path


def get_agent_tui_home() -> Path:
    """Return the agent-tui home directory.

    Reads AGENT_TUI_HOME env var, falls back to ~/.agent-tui.
    """
    return Path(os.getenv("AGENT_TUI_HOME", str(Path.home() / ".agent-tui")))
