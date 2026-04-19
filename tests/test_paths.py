from pathlib import Path
from agent_tui.utils.paths import get_agent_tui_home


def test_get_agent_tui_home_default(monkeypatch):
    monkeypatch.delenv("AGENT_TUI_HOME", raising=False)
    result = get_agent_tui_home()
    assert result == Path.home() / ".agent-tui"
    assert isinstance(result, Path)


def test_get_agent_tui_home_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_TUI_HOME", str(tmp_path))
    result = get_agent_tui_home()
    assert result == tmp_path


def test_get_agent_tui_home_empty_string(monkeypatch):
    monkeypatch.setenv("AGENT_TUI_HOME", "")
    result = get_agent_tui_home()
    assert result == Path.home() / ".agent-tui"
