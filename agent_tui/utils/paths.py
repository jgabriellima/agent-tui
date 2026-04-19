"""Path utilities for agent-tui home directory."""
import os
from pathlib import Path


def get_agent_tui_home() -> Path:
    """Return the agent-tui home directory.

    Reads AGENT_TUI_HOME env var, falls back to ~/.agent-tui.
    """
    env_val = os.getenv("AGENT_TUI_HOME", "").strip()
    return Path(env_val) if env_val else Path.home() / ".agent-tui"
