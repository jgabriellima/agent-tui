# agent-tui Integration Guide

Connect any agent backend to the TUI by implementing `AgentProvider` — one class, five methods.

---

## Quick start

```python
from agent_tui import AgentTUI
from agent_tui.protocols import (
    AgentProvider, AgentInfo, ModalHandler,
    ModalRequest, ModalResponse, StreamChunk,
)
from typing import Iterator

class MyProvider:
    def register_modal_handler(self, handler: ModalHandler) -> None: ...
    def stream_chat(self, message: str, images: list[str] | None = None) -> Iterator[StreamChunk]: ...
    def get_info(self) -> AgentInfo: ...
    def interrupt(self) -> None: ...
    def run_event_loop(self) -> None: ...  # Phase 1 only — see below

AgentTUI(provider=MyProvider(), skin="default").run()
```

No base class to inherit from. If `isinstance(MyProvider(), AgentProvider)` returns `True`, you're done.

---

## Protocol reference

### `StreamChunk`

Yielded by `stream_chat()` as the agent produces output.

| field | type | description |
|---|---|---|
| `type` | `"text" \| "tool_start" \| "tool_end" \| "tool_result" \| "reasoning" \| "error" \| "done"` | chunk kind |
| `content` | `str` | text content (for `text`, `reasoning`, `error`) |
| `tool_name` | `str` | tool identifier (for `tool_*` types) |
| `tool_input` | `dict` | tool arguments (for `tool_start`) |
| `tool_result` | `Any` | tool output (for `tool_result`) |
| `metadata` | `dict` | arbitrary extra data |

Every `stream_chat()` call **must** end with a `StreamChunk(type="done")`.

### `AgentInfo`

Returned by `get_info()`. Displayed in the status bar.

| field | type | description |
|---|---|---|
| `model` | `str` | model name, e.g. `"claude-opus-4-6"` |
| `provider` | `str` | provider name, e.g. `"anthropic"` |
| `context_used` | `int` | tokens used in current context |
| `context_limit` | `int` | model context window size |
| `session_id` | `str` | session identifier |

### `ModalRequest` / `ModalResponse`

The agent calls `handler.request_modal(req)` when it needs synchronous user input. The TUI displays the appropriate widget and blocks until the user responds.

**Request types:**

| type | widget | use case |
|---|---|---|
| `"sudo"` | password prompt (hidden input) | sudo / privilege escalation |
| `"approval"` | choice list | dangerous command approval |
| `"secret"` | hidden input + persist | API key / credential capture |
| `"clarify"` | choice list | agent asking a clarifying question |

`ModalRequest` fields: `type`, `question`, `choices: list[str]`, `default: int`, `metadata: dict`

`ModalResponse` fields: `selected: int` (index into `choices`), `text: str` (free text), `cancelled: bool`

---

## Implementing each method

### `register_modal_handler(handler)`

Called by `AgentTUI.run()` before the event loop starts. Store the handler and wire it to your agent's blocking-input callbacks.

```python
def register_modal_handler(self, handler: ModalHandler) -> None:
    self._modal_handler = handler
    # Wire to your existing callback system, e.g.:
    my_agent.set_sudo_callback(
        lambda: handler.request_modal(ModalRequest(type="sudo")).text
    )
```

### `stream_chat(message, images=None)`

Process a user turn and `yield` `StreamChunk` objects as output arrives. Called in a background thread — the TUI renders chunks as they come.

```python
def stream_chat(self, message: str, images=None) -> Iterator[StreamChunk]:
    for token in self._llm.stream(message):
        yield StreamChunk(type="text", content=token)
    yield StreamChunk(type="done")
```

To trigger a modal mid-stream (e.g. agent needs sudo):

```python
    resp = self._modal_handler.request_modal(ModalRequest(type="sudo"))
    # stream_chat blocks here until the user responds in the TUI
    password = resp.text
```

### `get_info()`

Returns snapshot metadata for the status bar. Called periodically (every ~500 ms) from a spinner thread — must be fast and non-blocking.

```python
def get_info(self) -> AgentInfo:
    return AgentInfo(
        model=self._agent.model,
        provider=self._agent.provider,
        context_used=self._agent.tokens_used,
        context_limit=self._agent.context_limit,
    )
```

### `interrupt()`

Called when the user presses the interrupt key (Ctrl-C during a turn). Signal your agent to stop the current generation.

```python
def interrupt(self) -> None:
    self._interrupted = True  # checked inside stream_chat()
    # or: self._agent.cancel()
```

### `run_event_loop()` *(Phase 1 only)*

In Phase 1, `AgentTUI.run()` delegates the event loop to the provider. Call your agent's existing blocking run method here.

```python
def run_event_loop(self) -> None:
    self._cli.run()  # blocks until the user exits
```

> **Phase 2 note:** Once `AgentTUI` owns the full `prompt_toolkit` event loop,
> `run_event_loop()` will be removed from the Protocol. Your provider will only
> need the four core methods above.

---

## Skin selection

`AgentTUI` ships 9 built-in skins. Pass the name at construction time:

```python
AgentTUI(provider=MyProvider(), skin="ares").run()
```

Built-in skins: `default`, `ares`, `mono`, `slate`, `daylight`, `warm-lightmode`, `poseidon`, `sisyphus`, `charizard`

User skins: drop a YAML file at `~/.agent-tui/skins/<name>.yaml` — auto-discovered at startup.

---

## Conformance check

Use `isinstance` with the `@runtime_checkable` Protocol to verify your provider before wiring it up:

```python
from agent_tui.protocols import AgentProvider
assert isinstance(my_provider, AgentProvider), "Missing required methods"
```

Or run the protocol test suite:

```bash
cd ~/workspaces/jambu/agent-tui
uv run pytest tests/test_protocols.py -v
```

The `test_echo_provider_is_agent_provider` test uses `EchoProvider` (in `examples/echo_provider.py`) as a reference. If you want a quick smoke test for your own provider, add a similar `isinstance` assertion in your test suite.

---

## Reference implementation

`examples/echo_provider.py` is a fully working `AgentProvider` you can run standalone:

```bash
cd ~/workspaces/jambu/agent-tui
uv run python examples/echo_provider.py
```

- Plain text → streamed word by word (simulates latency)
- `!<command>` → emits `tool_start` / `tool_result` / `tool_end` chunks
- `modal` → triggers a `ModalRequest(type="sudo")` round-trip

Copy `EchoProvider` as your starting point and replace each method body.

---

## Real-world example: HermesProvider

`hermes_adapter.py` in the `hermes-agent` repo shows how a large existing agent integrates:

```
hermes-agent/hermes_adapter.py        → HermesProvider(AgentProvider)
hermes-agent/cli.py (cmd_chat)        → AgentTUI(provider=HermesProvider(cli), skin=...).run()
```

`HermesProvider` bridges HermesCLI's existing callback system (`set_sudo_password_callback`, `set_approval_callback`, `set_secret_capture_callback`) to `ModalRequest`/`ModalResponse` — no changes to HermesCLI internals required.
