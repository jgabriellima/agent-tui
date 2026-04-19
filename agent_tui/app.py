"""AgentTUI — standalone terminal UI class.

Usage:
    from agent_tui import AgentTUI
    from my_project.adapter import MyProvider

    AgentTUI(provider=MyProvider(), skin="default").run()
"""
from __future__ import annotations

import queue
import threading
from typing import TYPE_CHECKING

from agent_tui.protocols import AgentProvider, ModalHandler, ModalRequest, ModalResponse, StreamChunk
from agent_tui.state import TUIState



class AgentTUI:
    """Standalone TUI that talks to any AgentProvider via Protocol.

    Parameters
    ----------
    provider:
        Any object satisfying the AgentProvider Protocol.
    skin:
        Name of a built-in skin or user skin from ~/.agent-tui/skins/.
        Defaults to "default".
    """

    def __init__(self, provider: AgentProvider, skin: str = "default") -> None:
        self._provider = provider
        self._skin_name = skin
        self._state = TUIState()
        self._app = None  # prompt_toolkit Application, set in _run_event_loop()
        self._last_invalidate: float = 0.0

    # ------------------------------------------------------------------
    # ModalHandler implementation
    # ------------------------------------------------------------------

    def request_modal(self, req: ModalRequest) -> ModalResponse:
        """Block until the user responds to the modal widget.

        Called from the provider's worker thread. Sets TUIState.modal_state
        so the correct widget appears, then blocks on a Queue until the user
        submits or cancels.
        """
        response_queue: queue.Queue = queue.Queue()
        self._state.modal_response_queue = response_queue  # set queue first
        self._state.modal_state = req                       # then make modal visible
        if self._app:
            self._app.invalidate()

        resp: ModalResponse = response_queue.get()  # blocks here

        self._state.modal_state = None            # hide modal first
        self._state.modal_response_queue = None   # then drop queue
        if self._app:
            self._app.invalidate()

        return resp

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _prepare(self) -> None:
        """Wire up the provider before the event loop starts."""
        from agent_tui.skins.engine import set_active_skin
        set_active_skin(self._skin_name)
        self._provider.register_modal_handler(self)

    def _invalidate(self, min_interval: float = 0.25) -> None:
        """Throttled UI invalidation."""
        import time as _time
        now = _time.monotonic()
        if self._app and (now - self._last_invalidate) >= min_interval:
            self._last_invalidate = now
            self._app.invalidate()

    def run(self) -> None:
        """Start the TUI event loop. Blocks until the user exits.

        Phase 1: delegates event loop to provider.run_event_loop().
        Phase 2: AgentTUI will own the full prompt_toolkit app, running
                 _spinner_loop() and _process_loop() as background threads.
        """
        self._prepare()
        self._run_event_loop()

    def _run_event_loop(self) -> None:
        """Run the TUI event loop.

        Phase 1: delegates to provider.run_event_loop(), which is a formal
        requirement of the AgentProvider Protocol. In Phase 2 (future),
        AgentTUI will own the full prompt_toolkit app directly and
        run_event_loop() will be removed from the Protocol.
        """
        if hasattr(self._provider, "run_event_loop"):
            self._provider.run_event_loop()
        else:
            raise NotImplementedError(
                "Provider must implement run_event_loop() (required by AgentProvider Protocol). "
                "In Phase 2, AgentTUI will own this directly."
            )

    def _spinner_loop(self) -> None:
        """Spinner animation thread — implemented in Phase 2."""

    def _process_loop(self) -> None:
        """Input processing thread — calls provider.stream_chat() in Phase 2."""

    def _on_chunk(self, chunk: "StreamChunk") -> None:
        """Handle a StreamChunk from provider.stream_chat() — Phase 2."""
