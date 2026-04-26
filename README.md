# agent-tui

Standalone terminal UI for AI agents. Swap any `AgentProvider`, keep the UX.

Built on [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) and [rich](https://github.com/Textualize/rich) for a polished, keyboard-driven interface that streams AI responses in real-time.

---

## Features

- **Protocol-based architecture** — Plug in any agent backend by implementing the `AgentProvider` interface
- **Streaming responses** — Real-time text, reasoning, and tool execution display
- **Modal system** — Built-in support for sudo prompts, approvals, secrets, and clarifying questions
- **Theming engine** — Customizable skins (default, ares, slate) with user-defined colors and layouts
- **Conversation management** — Persistent history, clear/reset commands
- **Slash commands** — `/history`, `/clear`, `/info` for quick access
- **Image support** — Drag-and-drop or paste images into the chat
- **Keyboard-first** — Vim-style navigation, customizable keybindings

---

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd agent-tui

# Install with uv (recommended)
uv sync

# Or with pip
pip install -e ".[dev]"
```

Requirements: Python 3.11+

---

## Quick Start

Run the bundled echo provider for a smoke test:

```bash
# Default skin
uv run python examples/echo_provider.py

# Ares skin (military/command aesthetic)
uv run python examples/echo_provider.py ares

# Slate skin (minimal/gray)
uv run python examples/echo_provider.py slate
```

### Using in Your Project

```python
from agent_tui import AgentTUI
from my_project.adapter import MyProvider  # Your AgentProvider implementation

AgentTUI(provider=MyProvider(), skin="default").run()
```

---

## Architecture

### AgentProvider Protocol

To integrate your agent backend, implement the `AgentProvider` protocol:

```python
from typing import Iterator
from agent_tui.protocols import AgentProvider, AgentInfo, StreamChunk, ModalHandler

class MyProvider:
    def register_modal_handler(self, handler: ModalHandler) -> None:
        """Store the handler for synchronous user prompts."""
        self._modal_handler = handler

    def stream_chat(self, message: str, images: list[str] | None = None) -> Iterator[StreamChunk]:
        """Process a message and yield response chunks."""
        # Handle slash commands (optional — implement your own)
        if message.strip() == "/history":
            yield from self._show_history()
            return
        elif message.strip() == "/clear":
            self._history.clear()
            yield StreamChunk(type="text", content="History cleared.")
            yield StreamChunk(type="done")
            return

        # Yield text chunks
        yield StreamChunk(type="text", content="Hello, ")
        yield StreamChunk(type="text", content="world!")

        # Yield reasoning (shown in collapsible panel)
        yield StreamChunk(type="reasoning", content="Analyzing user intent...")

        # Yield tool calls
        yield StreamChunk(type="tool_start", tool_name="search", tool_input={"query": "test"})
        yield StreamChunk(type="tool_result", tool_name="search", tool_result={"results": [...]})
        yield StreamChunk(type="tool_end", tool_name="search")

        # Signal completion
        yield StreamChunk(type="done")

    def get_info(self) -> AgentInfo:
        """Return runtime info for the status bar."""
        return AgentInfo(
            model="gpt-4",
            provider="openai",
            context_used=1024,
            context_limit=8192,
            session_id="sess_abc123"
        )

    def interrupt(self) -> None:
        """Signal the agent to stop the current turn."""
        # Handle interruption logic
        pass
```

**Important:** The TUI does not define slash commands — your `AgentProvider` implementation receives the raw user message via `stream_chat()` and decides how to handle it. If you want slash commands like `/history`, `/clear`, or `/info`, implement them in your provider by checking the message content before processing it as a normal chat message.

### StreamChunk Types

| Type | Purpose |
|------|---------|
| `text` | Normal response text |
| `reasoning` | Chain-of-thought / thinking blocks |
| `tool_start` | Tool execution begins |
| `tool_result` | Tool execution completes with data |
| `tool_end` | Tool execution finalized |
| `error` | Agent error message |
| `done` | Response stream complete |

### Modal System

Request synchronous user input during agent execution:

```python
from agent_tui.protocols import ModalRequest, ModalResponse

# In your provider's stream_chat method
req = ModalRequest(
    type="sudo",  # or "approval", "secret", "clarify"
    question="Enter sudo password:",
    choices=[],  # For "clarify" type
    default=0
)
resp: ModalResponse = self._modal_handler.request_modal(req)

if resp.cancelled:
    # Handle cancellation
    pass
else:
    # Use resp.text or resp.selected
    password = resp.text
```

---

## Skins and Theming

Built-in skins:

| Skin | Description |
|------|-------------|
| `default` | Gold and dark blue, professional |
| `ares` | Military command aesthetic |
| `slate` | Minimal gray monochrome |

### Creating a Custom Skin

Create `~/.agent-tui/skins/mytheme.yaml`:

```yaml
name: mytheme
colors:
  primary: "#FFD700"      # Gold accents
  secondary: "#1E3A5F"   # Dark blue
  background: "#0D1117"  # Deep black
  text: "#E6EDF3"        # Off-white
  success: "#3FB950"     # Green
  warning: "#D29922"       # Amber
  error: "#F85149"       # Red
  muted: "#8B949E"       # Gray
  border: "#30363D"      # Panel borders

layout:
  chat_width: 80
  show_timestamps: true
  compact_mode: false
```

Load it:

```python
AgentTUI(provider=MyProvider(), skin="mytheme").run()
```

---

## Project Structure

```
agent-tui/
├── agent_tui/
│   ├── __init__.py       # Public API exports
│   ├── app.py            # AgentTUI class (prompt_toolkit app)
│   ├── protocols.py      # Typed protocols (AgentProvider, etc.)
│   ├── state.py          # TUIState (conversation, modal state)
│   ├── skins/
│   │   ├── engine.py     # Skin loading and color resolution
│   │   └── ...           # Built-in skin definitions
│   └── utils/
│       ├── banner.py     # Welcome screen, ASCII art
│       ├── colors.py     # Color utilities
│       └── paths.py      # Path resolution (~/.agent-tui)
├── examples/
│   └── echo_provider.py  # Mock provider for testing
├── tests/
│   └── ...               # pytest suite
├── pyproject.toml        # Package metadata
└── README.md             # This file
```

---

## Testing

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=agent_tui

# Run specific test file
uv run pytest tests/test_app.py -v
```

---

## Slash Commands

Slash commands are **not built into the TUI** — they are a convention implemented by your `AgentProvider`. The TUI sends raw user input to `stream_chat()`; it's the provider's responsibility to detect and handle commands starting with `/`.

### Common Pattern

```python
def stream_chat(self, message: str, images: list[str] | None = None) -> Iterator[StreamChunk]:
    msg = message.strip()

    # Slash command dispatch
    if msg == "/history":
        yield from self._cmd_history()
    elif msg == "/clear":
        yield from self._cmd_clear()
    elif msg == "/info":
        yield from self._cmd_info()
    else:
        # Normal chat processing
        yield from self._process_chat(message, images)

def _cmd_history(self) -> Iterator[StreamChunk]:
    """Show conversation history."""
    for role, content in self._history:
        yield StreamChunk(type="text", content=f"{role}: {content[:80]}...\n")
    yield StreamChunk(type="done")

def _cmd_clear(self) -> Iterator[StreamChunk]:
    """Clear conversation history."""
    self._history.clear()
    yield StreamChunk(type="text", content="History cleared.\n")
    yield StreamChunk(type="done")

def _cmd_info(self) -> Iterator[StreamChunk]:
    """Show agent runtime info."""
    info = self.get_info()
    yield StreamChunk(type="text", content=f"Model: {info.model}\n")
    yield StreamChunk(type="done")
```

### Recommended Commands

| Command | Purpose |
|---------|---------|
| `/history` | Show conversation log |
| `/clear` | Clear history and reset context |
| `/info` | Display model, provider, token usage |
| `/help` | Show available commands |

### Exposing Commands to the TUI (Autocomplete)

The TUI supports autocompletion for slash commands. Two ways to configure:

**Option 1: Pass commands to AgentTUI constructor**

```python
from agent_tui import AgentTUI

slash_commands = [
    ("/history", "Show conversation history"),
    ("/clear", "Clear conversation history"),
    ("/info", "Show agent runtime info"),
]

AgentTUI(provider=MyProvider(), skin="default", slash_commands=slash_commands).run()
```

**Option 2: Implement `get_slash_commands()` in your provider**

```python
from agent_tui.protocols import SlashCommand
from typing import Iterator

class MyProvider:
    def get_slash_commands(self) -> list[SlashCommand]:
        """Return available slash commands for TUI autocompletion."""
        return [
            SlashCommand("/history", "Show conversation history"),
            SlashCommand("/clear", "Clear conversation history"),
            SlashCommand("/info", "Show agent runtime info"),
        ]

    def stream_chat(self, message: str, images=None) -> Iterator[StreamChunk]:
        # Handle commands
        msg = message.strip()
        if msg == "/history":
            yield from self._cmd_history()
        # ... etc
```

The TUI will automatically detect commands from the provider and enable autocompletion when the user types `/`.

---

## Demo Commands (Echo Provider)

When running `examples/echo_provider.py`, try these commands:

| Command | Behavior |
|---------|----------|
| `hello` / `hi` | Greeting with help text |
| `think <topic>` | Streamed reasoning chunks |
| `tools` | Multi-step tool call sequence |
| `search <query>` | Simulated web search tool |
| `error` | Simulated agent error |
| `long` | Long streaming response (scroll test) |
| `modal` | Sudo password prompt |
| `approve` | Dangerous command approval |
| `clarify` | Choice list modal |
| `secret` | API key capture modal |
| `!<cmd>` | Simulated shell command |
| `/history` | Show conversation history |
| `/clear` | Clear conversation |
| `/info` | Show mock agent info |

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Run tests (`uv run pytest`)
5. Commit your changes (`git commit -m 'Add amazing feature'`)
6. Push to the branch (`git push origin feature/amazing-feature`)
7. Open a Pull Request

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Enter` | Send message |
| `Ctrl+C` / `Ctrl+D` | Exit TUI |
| `Ctrl+L` | Clear screen |
| `↑` / `↓` | Navigate history |
| `Tab` | Complete slash command |
| `Esc` | Cancel modal / close panel |

---

## Development & Release

### Setup

```bash
# Install dev dependencies
make install-dev

# Or with uv directly
uv sync --extra dev
```

### Automated Release Workflow

The project uses an automated release system based on conventional commits:

```bash
# 1. Create a new release (auto-determines version bump)
make new-release

# This will:
# - Run tests and linting
# - Generate AI-powered release notes using OpenAI
# - Determine version bump (major/minor/patch) from commits
# - Update version in pyproject.toml and __init__.py
# - Create git commit and tag
# - Save release notes to releases/vX.Y.Z.md

# 2. Review the release
git show v0.1.0
cat releases/v0.1.0.md

# 3. Push to remote
git push origin main --tags

# 4. Publish to PyPI
make publish
```

### Version Bumping Rules

The system automatically determines version bumps based on conventional commits:

| Commit Type | Version Bump |
|-------------|--------------|
| `BREAKING CHANGE:` or `!:` | **major** (1.0.0 → 2.0.0) |
| `feat:` | **minor** (0.1.0 → 0.2.0) |
| `fix:`, `refactor:`, `docs:`, etc. | **patch** (0.1.0 → 0.1.1) |

### Manual Commands

```bash
# Run tests
make test

# Run linter
make lint

# Pre-release checks (tests + lint)
make check

# Clean build artifacts
make clean

# Get current/next version
make version-current
make version-next
```

### Environment Setup

Create a `.env` file with your API keys:

```bash
# Required for AI-generated release notes
OPENAI_API_KEY=sk-...

# Optional: for PyPI publishing (or use ~/.pypirc)
TWINE_USERNAME=__token__
TWINE_PASSWORD=pypi-...
```

---

## Changelog

See [releases/](releases/) directory for detailed release notes.
