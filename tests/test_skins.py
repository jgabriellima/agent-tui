import pytest
from agent_tui.skins.engine import (
    SkinConfig,
    load_skin,
    list_skins,
    get_active_skin,
    set_active_skin,
    get_prompt_toolkit_style_overrides,
)

BUILTIN_SKIN_NAMES = [
    "default", "ares", "mono", "slate", "daylight",
    "warm-lightmode", "poseidon", "sisyphus", "charizard",
]


@pytest.mark.parametrize("name", BUILTIN_SKIN_NAMES)
def test_builtin_skin_loads(name):
    skin = load_skin(name)
    assert isinstance(skin, SkinConfig)
    assert skin.name == name
    assert "banner_border" in skin.colors
    assert "banner_title" in skin.colors


def test_skin_inherits_defaults_from_default_skin():
    skin = load_skin("mono")
    assert skin.colors.get("ui_ok") is not None


def test_unknown_skin_falls_back_to_default():
    skin = load_skin("does-not-exist-xyz")
    assert skin.name == "default"


def test_list_skins_includes_all_builtins():
    skins = list_skins()
    names = [s["name"] for s in skins]
    for name in BUILTIN_SKIN_NAMES:
        assert name in names


def test_set_and_get_active_skin():
    set_active_skin("slate")
    skin = get_active_skin()
    assert skin.name == "slate"
    set_active_skin("default")


def test_get_prompt_toolkit_style_overrides_returns_dict():
    set_active_skin("default")
    styles = get_prompt_toolkit_style_overrides()
    assert isinstance(styles, dict)
    assert "input-area" in styles
    assert "status-bar" in styles


def test_user_skin_from_yaml(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_TUI_HOME", str(tmp_path))
    skins_dir = tmp_path / "skins"
    skins_dir.mkdir()
    skin_yaml = skins_dir / "testtheme.yaml"
    skin_yaml.write_text("""
name: testtheme
description: Test theme
colors:
  banner_border: "#123456"
""")
    skin = load_skin("testtheme")
    assert skin.name == "testtheme"
    assert skin.colors["banner_border"] == "#123456"
    assert "banner_title" in skin.colors
