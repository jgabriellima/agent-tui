"""AgentTUI — standalone terminal UI class.

Usage:
    from agent_tui import AgentTUI
    from my_project.adapter import MyProvider

    AgentTUI(provider=MyProvider(), skin="default").run()
"""
from __future__ import annotations

import io
import queue
import shutil
import threading
import time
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
    slash_commands:
        Optional list of slash commands for autocompletion.
        If not provided, will try to get from provider.get_slash_commands().
    """

    def __init__(
        self,
        provider: AgentProvider,
        skin: str = "default",
        slash_commands: list[tuple[str, str]] | None = None,
    ) -> None:
        self._provider = provider
        self._skin_name = skin
        self._slash_commands = slash_commands
        self._state = TUIState()
        self._app = None
        self._last_invalidate: float = 0.0
        self._approval_selected: int = 0
        self._clarify_selected: int = 0

    def _build_slash_completer(self):
        """Build a WordCompleter for slash commands from provider or init param."""
        from prompt_toolkit.completion import WordCompleter

        commands: list[tuple[str, str]] = []

        # Priority 1: explicit slash_commands passed to __init__
        if self._slash_commands is not None:
            commands = self._slash_commands
        # Priority 2: try to get from provider
        elif hasattr(self._provider, "get_slash_commands"):
            try:
                from agent_tui.protocols import SlashCommand

                provider_cmds = self._provider.get_slash_commands()
                if provider_cmds:
                    commands = [
                        (cmd.name, cmd.description)
                        for cmd in provider_cmds
                        if isinstance(cmd, SlashCommand)
                    ]
            except Exception:
                pass  # Provider doesn't implement get_slash_commands or failed

        if not commands:
            return None

        words = [cmd[0] for cmd in commands]
        meta_dict = {cmd[0]: cmd[1] for cmd in commands if cmd[1]}

        return WordCompleter(
            words,
            pattern=r'^/',  # Only trigger on slash at start
            sentence=True,
            meta_dict=meta_dict,
        )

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
        # Write order: queue first, then make modal visible (thread safety)
        self._state.modal_response_queue = response_queue
        self._state.modal_state = req

        # Reset selection state for choice modals
        if req.type == "approval":
            self._approval_selected = req.default
        elif req.type == "clarify":
            self._clarify_selected = req.default

        if self._app:
            self._app.invalidate()

        resp: ModalResponse = response_queue.get()  # blocks here

        # Cleanup order: hide modal first, then drop queue (thread safety)
        self._state.modal_state = None
        self._state.modal_response_queue = None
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
        now = time.monotonic()
        if self._app and (now - self._last_invalidate) >= min_interval:
            self._last_invalidate = now
            self._app.invalidate()

    def run(self) -> None:
        """Start the TUI event loop. Blocks until the user exits.

        Phase 1: if the provider implements run_event_loop(), delegates to it
                 (e.g. HermesProvider → HermesCLI.run()).
        Phase 2: AgentTUI owns the full prompt_toolkit app directly.
        """
        self._prepare()
        self._run_event_loop()

    def _run_event_loop(self) -> None:
        if hasattr(self._provider, "run_event_loop"):
            # Phase 1: provider owns the event loop (e.g. HermesCLI.run())
            self._provider.run_event_loop()
        else:
            # Phase 2: AgentTUI owns the full TUI
            self._run_standalone_tui()

    # ------------------------------------------------------------------
    # Phase 2: standalone prompt_toolkit TUI
    # ------------------------------------------------------------------

    def _run_standalone_tui(self) -> None:
        """Full-screen TUI using the same architecture as HermesCLI.run().

        Uses full_screen=False + patch_stdout(), so rich output scrolls
        naturally above the fixed input/status bar at the bottom.
        """
        from prompt_toolkit import Application
        from prompt_toolkit.filters import Condition
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, HSplit, Window, FormattedTextControl
        from prompt_toolkit.layout.containers import ConditionalContainer
        from prompt_toolkit.layout.dimension import Dimension
        from prompt_toolkit.layout.processors import PasswordProcessor, ConditionalProcessor
        from prompt_toolkit.patch_stdout import patch_stdout
        from prompt_toolkit.styles import Style
        from prompt_toolkit.widgets import TextArea
        from rich.console import Console

        state = self._state
        skin = None
        try:
            from agent_tui.skins.engine import get_active_skin
            skin = get_active_skin()
        except Exception:
            pass

        # ── Skin values ────────────────────────────────────────────────
        def _color(key: str, fallback: str) -> str:
            try:
                return skin.get_color(key, fallback) if skin else fallback
            except Exception:
                return fallback

        prompt_symbol = (skin.get_branding("prompt_symbol", "❯ ") if skin else "❯ ")
        agent_name = (skin.get_branding("agent_name", "Agent") if skin else "Agent")
        tool_prefix = (skin.tool_prefix if skin else "┊")
        tool_emojis: dict = (skin.tool_emojis if skin else {})

        spinner_faces: list[str] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        thinking_faces: list[str] = spinner_faces
        if skin:
            try:
                thinking_faces = skin.spinner.get("thinking_faces", spinner_faces) or spinner_faces
                spinner_faces = thinking_faces
            except Exception:
                pass

        spinner_idx = [0]

        # ── Console that works correctly inside patch_stdout ───────────
        # Rich Console writes to a StringIO buffer (force_terminal=True so
        # it emits ANSI codes), then each line is routed through prompt_toolkit's
        # print_formatted_text(ANSI(...)) — the same pattern as HermesCLI's
        # ChatConsole. A plain Console writing to sys.stdout races with the
        # prompt_toolkit renderer and leaks raw escape sequences.
        from prompt_toolkit import print_formatted_text as _pt_print
        from prompt_toolkit.formatted_text import ANSI as _PT_ANSI

        class _PatchConsole:
            def print(self, *args, **kwargs):
                import io as _io
                import shutil as _shutil
                buf = _io.StringIO()
                inner = Console(
                    file=buf,
                    force_terminal=True,
                    color_system="truecolor",
                    highlight=False,
                    width=_shutil.get_terminal_size((80, 24)).columns,
                )
                inner.print(*args, **kwargs)
                rendered = buf.getvalue()
                for line in rendered.rstrip("\n").split("\n"):
                    _pt_print(_PT_ANSI(line))

        console = _PatchConsole()

        # ── Prompt (dynamic — reflects modal / agent state) ────────────
        def get_prompt():
            ms = state.modal_state
            if ms:
                if ms.type == "sudo":
                    return [("class:sudo-prompt", "🔐 ")]
                if ms.type == "secret":
                    return [("class:sudo-prompt", "🔑 ")]
                if ms.type in ("approval", "clarify"):
                    return [("class:prompt-working", "? ")]
            if state.agent_running:
                frame = spinner_faces[spinner_idx[0] % len(spinner_faces)]
                return [("class:prompt-working", f"{frame} ")]
            return [("class:prompt", prompt_symbol)]

        # ── Slash command completer ────────────────────────────────────
        slash_completer = self._build_slash_completer()

        # ── Input area ─────────────────────────────────────────────────
        input_area = TextArea(
            height=Dimension(min=1, max=8, preferred=1),
            prompt=get_prompt,
            style="class:input-area",
            multiline=True,
            wrap_lines=True,
            completer=slash_completer,
            complete_while_typing=True,
        )

        # Password masking for sudo / secret modals
        input_area.control.input_processors.append(
            ConditionalProcessor(
                PasswordProcessor(),
                filter=Condition(
                    lambda: state.modal_state is not None
                    and state.modal_state.type in ("sudo", "secret")
                ),
            )
        )

        # Dynamic height — expands with content, caps at 8 lines
        def _input_height():
            try:
                from prompt_toolkit.application import get_app
                from prompt_toolkit.utils import get_cwidth
                doc = input_area.buffer.document
                try:
                    cols = get_app().output.get_size().columns
                except Exception:
                    cols = shutil.get_terminal_size((80, 24)).columns
                prompt_w = max(2, get_cwidth(prompt_symbol))
                avail = max(10, cols - prompt_w)
                visual_lines = sum(
                    max(1, -(-get_cwidth(line) // avail)) if get_cwidth(line) > 0 else 1
                    for line in doc.lines
                )
                return min(max(visual_lines, 1), 8)
            except Exception:
                return 1

        input_area.window.height = _input_height

        # ── Status bar ─────────────────────────────────────────────────
        def get_status_fragments():
            info = state.agent_info
            try:
                from prompt_toolkit.application import get_app
                width = get_app().output.get_size().columns
            except Exception:
                width = shutil.get_terminal_size((80, 24)).columns

            frags = []
            name_str = f" {agent_name} "
            frags.append(("class:status-bar-strong", name_str))
            frags.append(("class:status-bar-dim", "│"))

            if info:
                model_str = info.model or "—"
                provider_str = info.provider or ""
                frags.append(("class:status-bar", f" {model_str}"))
                if provider_str:
                    frags.append(("class:status-bar-dim", f" ({provider_str})"))
                if info.context_limit:
                    pct = int(info.context_used / info.context_limit * 100) if info.context_limit else 0
                    ctx_color = (
                        "class:status-bar-bad" if pct > 80
                        else "class:status-bar-warn" if pct > 60
                        else "class:status-bar-good"
                    )
                    frags.append(("class:status-bar-dim", " │"))
                    frags.append((ctx_color, f" ctx {pct}% "))
                else:
                    frags.append(("class:status-bar", " "))
            else:
                frags.append(("class:status-bar-dim", " — "))

            if state.agent_running:
                frame = spinner_faces[spinner_idx[0] % len(spinner_faces)]
                frags.append(("class:status-bar-dim", "│"))
                frags.append(("class:status-bar-warn", f" {frame} working… "))

            # Right-align skin name
            left_len = sum(len(t) for _, t in frags)
            skin_label = f" {self._skin_name} "
            pad = max(0, width - left_len - len(skin_label))
            frags.append(("class:status-bar-dim", " " * pad + skin_label))
            return frags

        status_bar = Window(
            content=FormattedTextControl(get_status_fragments),
            height=1,
            wrap_lines=False,
        )

        # ── Horizontal rules ───────────────────────────────────────────
        rule_color = _color("banner_border", "#CD7F32")
        input_rule = Window(char="─", height=1, style=f"fg:{rule_color}")

        # ── Panel helpers (mirrored from HermesCLI) ────────────────────
        def _panel_line(lines, border_cls, content_cls, text, width):
            lines.append((border_cls, "│ "))
            lines.append((content_cls, text.ljust(max(0, width - 2))))
            lines.append((border_cls, " │\n"))

        def _panel_blank(lines, border_cls, width):
            lines.append((border_cls, "│" + (" " * width) + "│\n"))

        # ── Sudo modal ─────────────────────────────────────────────────
        def _get_sudo_display():
            ms = state.modal_state
            if not ms or ms.type != "sudo":
                return []
            title = "🔐 Sudo Password Required"
            body = ms.question or "Enter password below (hidden), or press Enter to skip"
            w = max(len(title), len(body)) + 4
            lines = []
            lines.append(("class:sudo-border", "╭─ "))
            lines.append(("class:sudo-title", title))
            lines.append(("class:sudo-border", " " + "─" * max(0, w - len(title) - 3) + "╮\n"))
            _panel_blank(lines, "class:sudo-border", w)
            _panel_line(lines, "class:sudo-border", "class:sudo-text", body, w)
            _panel_blank(lines, "class:sudo-border", w)
            lines.append(("class:sudo-border", "╰" + "─" * w + "╯\n"))
            return lines

        sudo_widget = ConditionalContainer(
            Window(FormattedTextControl(_get_sudo_display), wrap_lines=True),
            filter=Condition(lambda: state.modal_state is not None and state.modal_state.type == "sudo"),
        )

        # ── Secret modal ───────────────────────────────────────────────
        def _get_secret_display():
            ms = state.modal_state
            if not ms or ms.type != "secret":
                return []
            title = "🔑 Secret Required"
            body = ms.question or "Enter secret below (hidden), or press Enter to skip"
            w = max(len(title), len(body)) + 4
            lines = []
            lines.append(("class:sudo-border", "╭─ "))
            lines.append(("class:sudo-title", title))
            lines.append(("class:sudo-border", " " + "─" * max(0, w - len(title) - 3) + "╮\n"))
            _panel_blank(lines, "class:sudo-border", w)
            _panel_line(lines, "class:sudo-border", "class:sudo-text", body, w)
            _panel_blank(lines, "class:sudo-border", w)
            lines.append(("class:sudo-border", "╰" + "─" * w + "╯\n"))
            return lines

        secret_widget = ConditionalContainer(
            Window(FormattedTextControl(_get_secret_display), wrap_lines=True),
            filter=Condition(lambda: state.modal_state is not None and state.modal_state.type == "secret"),
        )

        # ── Approval modal ─────────────────────────────────────────────
        def _get_approval_display():
            ms = state.modal_state
            if not ms or ms.type != "approval":
                return []
            title = "⚠  Approval Required"
            question = ms.question or "Allow this action?"
            choices = ms.choices or ["yes", "no"]
            w = max(len(title), max((len(c) for c in choices), default=0) + 6, len(question) + 4) + 4
            lines = []
            lines.append(("class:approval-border", "╭─ "))
            lines.append(("class:approval-title", title))
            lines.append(("class:approval-border", " " + "─" * max(0, w - len(title) - 3) + "╮\n"))
            _panel_blank(lines, "class:approval-border", w)
            _panel_line(lines, "class:approval-border", "class:approval-desc", question, w)
            _panel_blank(lines, "class:approval-border", w)
            sel = self._approval_selected
            for i, choice in enumerate(choices):
                style = "class:approval-selected" if i == sel else "class:approval-choice"
                prefix = "❯ " if i == sel else "  "
                _panel_line(lines, "class:approval-border", style, f"{prefix}{choice}", w)
            _panel_blank(lines, "class:approval-border", w)
            _panel_line(lines, "class:approval-border", "class:approval-cmd", "↑↓ select  Enter confirm  Esc cancel", w)
            _panel_blank(lines, "class:approval-border", w)
            lines.append(("class:approval-border", "╰" + "─" * w + "╯\n"))
            return lines

        approval_widget = ConditionalContainer(
            Window(FormattedTextControl(_get_approval_display), wrap_lines=True),
            filter=Condition(lambda: state.modal_state is not None and state.modal_state.type == "approval"),
        )

        # ── Clarify modal ──────────────────────────────────────────────
        def _get_clarify_display():
            ms = state.modal_state
            if not ms or ms.type != "clarify":
                return []
            title = "? Agent needs your input"
            question = ms.question or ""
            choices = ms.choices or []
            w = max(len(title), max((len(c) for c in choices), default=0) + 6, len(question) + 4) + 4
            lines = []
            lines.append(("class:clarify-border", "╭─ "))
            lines.append(("class:clarify-title", title))
            lines.append(("class:clarify-border", " " + "─" * max(0, w - len(title) - 3) + "╮\n"))
            _panel_blank(lines, "class:clarify-border", w)
            _panel_line(lines, "class:clarify-border", "class:clarify-question", question, w)
            _panel_blank(lines, "class:clarify-border", w)
            sel = self._clarify_selected
            for i, choice in enumerate(choices):
                style = "class:clarify-selected" if i == sel else "class:clarify-choice"
                prefix = "❯ " if i == sel else "  "
                _panel_line(lines, "class:clarify-border", style, f"{prefix}{choice}", w)
            _panel_blank(lines, "class:clarify-border", w)
            lines.append(("class:clarify-border", "╰" + "─" * w + "╯\n"))
            return lines

        clarify_widget = ConditionalContainer(
            Window(FormattedTextControl(_get_clarify_display), wrap_lines=True),
            filter=Condition(lambda: state.modal_state is not None and state.modal_state.type == "clarify"),
        )

        # ── Layout ─────────────────────────────────────────────────────
        layout = Layout(
            HSplit([
                sudo_widget,
                secret_widget,
                approval_widget,
                clarify_widget,
                status_bar,
                input_rule,
                input_area,
            ]),
            focused_element=input_area,
        )

        # ── Key bindings ───────────────────────────────────────────────
        kb = KeyBindings()

        def _modal_text_type() -> str | None:
            """Return 'sudo'/'secret' if a text-input modal is active, else None."""
            ms = state.modal_state
            return ms.type if ms and ms.type in ("sudo", "secret") else None

        def _modal_choice_type() -> str | None:
            ms = state.modal_state
            return ms.type if ms and ms.type in ("approval", "clarify") else None

        @kb.add("enter")
        def handle_enter(event):
            ms = state.modal_state
            text = event.app.current_buffer.text

            # --- Text-input modal: submit typed text ---
            if ms and ms.type in ("sudo", "secret"):
                event.app.current_buffer.text = ""
                if state.modal_response_queue:
                    state.modal_response_queue.put(ModalResponse(text=text))
                return

            # --- Choice modal: confirm selection ---
            if ms and ms.type == "approval":
                if state.modal_response_queue:
                    state.modal_response_queue.put(ModalResponse(selected=self._approval_selected))
                return
            if ms and ms.type == "clarify":
                if state.modal_response_queue:
                    state.modal_response_queue.put(ModalResponse(selected=self._clarify_selected))
                return

            # --- Agent running: ignore Enter ---
            if state.agent_running:
                return

            # --- Normal: submit to agent ---
            text = text.strip()
            if not text:
                return
            event.app.current_buffer.text = ""
            state.agent_running = True
            event.app.invalidate()
            threading.Thread(
                target=self._run_turn,
                args=(text, event.app, console, tool_prefix, tool_emojis),
                daemon=True,
            ).start()

        @kb.add("up")
        def handle_up(event):
            ms = state.modal_state
            if ms and ms.type == "approval" and ms.choices:
                self._approval_selected = (self._approval_selected - 1) % len(ms.choices)
                event.app.invalidate()
            elif ms and ms.type == "clarify" and ms.choices:
                self._clarify_selected = (self._clarify_selected - 1) % len(ms.choices)
                event.app.invalidate()
            else:
                # Normal: pass through to buffer (history)
                event.app.current_buffer.history_backward()

        @kb.add("down")
        def handle_down(event):
            ms = state.modal_state
            if ms and ms.type == "approval" and ms.choices:
                self._approval_selected = (self._approval_selected + 1) % len(ms.choices)
                event.app.invalidate()
            elif ms and ms.type == "clarify" and ms.choices:
                self._clarify_selected = (self._clarify_selected + 1) % len(ms.choices)
                event.app.invalidate()
            else:
                event.app.current_buffer.history_forward()

        @kb.add("escape")
        def handle_escape(event):
            ms = state.modal_state
            if ms and state.modal_response_queue:
                state.modal_response_queue.put(ModalResponse(cancelled=True))

        @kb.add("c-c")
        def handle_ctrl_c(event):
            ms = state.modal_state
            if ms and state.modal_response_queue:
                state.modal_response_queue.put(ModalResponse(cancelled=True))
                return
            if state.agent_running:
                self._provider.interrupt()
                return
            event.app.exit()

        @kb.add("c-d")
        def handle_ctrl_d(event):
            if not state.agent_running:
                state.should_exit = True
                event.app.exit()

        # ── Style ──────────────────────────────────────────────────────
        accent = _color("banner_title", "#FFD700")
        border = _color("banner_border", "#CD7F32")
        text_color = _color("banner_text", "#FFF8DC")
        dim_color = _color("banner_dim", "#8B8682")

        style = Style.from_dict({
            "input-area": text_color,
            "prompt": text_color,
            "prompt-working": "#888888 italic",
            "status-bar": f"bg:#1a1a2e {text_color}",
            "status-bar-strong": f"bg:#1a1a2e {accent} bold",
            "status-bar-dim": f"bg:#1a1a2e {dim_color}",
            "status-bar-good": "bg:#1a1a2e #8FBC8F bold",
            "status-bar-warn": "bg:#1a1a2e #FFD700 bold",
            "status-bar-bad": "bg:#1a1a2e #FF8C00 bold",
            "sudo-border": border,
            "sudo-title": "#FF6B6B bold",
            "sudo-prompt": "#FF6B6B bold",
            "sudo-text": text_color,
            "approval-border": border,
            "approval-title": "#FF8C00 bold",
            "approval-desc": f"{text_color} bold",
            "approval-cmd": "#888888 italic",
            "approval-selected": f"{accent} bold",
            "approval-choice": "#AAAAAA",
            "clarify-border": border,
            "clarify-title": f"{accent} bold",
            "clarify-question": f"{text_color} bold",
            "clarify-selected": f"{accent} bold",
            "clarify-choice": "#AAAAAA",
        })

        # ── Application ────────────────────────────────────────────────
        app = Application(
            layout=layout,
            key_bindings=kb,
            style=style,
            full_screen=False,
            mouse_support=False,
        )
        self._app = app

        # Store active skin for _run_turn to use when rendering user messages
        self._active_skin = skin

        # ── Spinner animation thread ───────────────────────────────────
        def _spinner_loop():
            while not state.should_exit:
                if state.agent_running:
                    spinner_idx[0] = (spinner_idx[0] + 1) % len(spinner_faces)
                    self._invalidate(min_interval=0.12)
                time.sleep(0.12)

        threading.Thread(target=_spinner_loop, daemon=True).start()

        # ── Status bar refresh thread (get_info polling) ───────────────
        def _info_loop():
            while not state.should_exit:
                try:
                    state.agent_info = self._provider.get_info()
                    self._invalidate(min_interval=0.5)
                except Exception:
                    pass
                time.sleep(0.5)

        threading.Thread(target=_info_loop, daemon=True).start()

        # ── Banner (printed before patch_stdout — uses plain rich Console) ──
        _banner_console = Console(highlight=False)
        try:
            from agent_tui.utils.banner import build_simple_banner
            build_simple_banner(_banner_console, skin=skin)
        except Exception:
            _banner_console.print(f"[bold]{agent_name}[/] ready. Ctrl-D to exit.")

        # ── Run ────────────────────────────────────────────────────────
        try:
            with patch_stdout():
                app.run()
        except (EOFError, KeyboardInterrupt, BrokenPipeError):
            pass
        finally:
            state.should_exit = True

    def _run_turn(
        self,
        text: str,
        app,
        console,
        tool_prefix: str,
        tool_emojis: dict,
    ) -> None:
        """Call provider.stream_chat() in a background thread and render chunks.

        All output goes through prompt_toolkit's print_formatted_text(ANSI(...))
        so it is safe inside the patch_stdout context.
        """
        import shutil
        from prompt_toolkit import print_formatted_text as _pt_print
        from prompt_toolkit.formatted_text import ANSI as _PT_ANSI
        from rich.markup import escape as _esc

        skin = getattr(self, "_active_skin", None)

        def _c(key, fallback):
            try:
                return skin.get_color(key, fallback) if skin else fallback
            except Exception:
                return fallback

        def _b(key, fallback):
            try:
                return skin.get_branding(key, fallback) if skin else fallback
            except Exception:
                return fallback

        accent = _c("ui_accent", "#CD7F32")
        border = _c("banner_border", "#CD7F32")
        title_color = _c("banner_title", "#FFD700")
        text_color = _c("banner_text", "#FFF8DC")
        dim_color = _c("banner_dim", "#888888")
        response_label = _b("response_label", " Agent ").strip()
        cols = shutil.get_terminal_size((80, 24)).columns

        # ── User message header ────────────────────────────────────────
        sep = "─" * min(cols - 1, 78)
        console.print(f"\n[{accent}]{sep}[/]")
        console.print(f"[bold {accent}]●[/] [bold {text_color}]{_esc(text)}[/]")
        _pt_print(_PT_ANSI(""))  # blank line

        # ── Agent response header ──────────────────────────────────────
        label_str = f" {response_label} "
        side = max(0, (min(cols - 1, 78) - len(label_str))) // 2
        console.print(
            f"[{border}]{'─' * side}[/][bold {title_color}]{label_str}[/][{border}]{'─' * side}[/]"
        )
        _pt_print(_PT_ANSI(""))  # blank line

        # Text chunks are buffered and flushed line-by-line.
        # print_formatted_text(end="") breaks inside patch_stdout because
        # prompt_toolkit redraws the prompt after each call, wiping partial lines.
        _text_buf: list[str] = []

        def _flush_text() -> None:
            if not _text_buf:
                return
            combined = "".join(_text_buf)
            _text_buf.clear()
            if not combined:
                return
            # Split on newlines so each segment becomes its own patched print call.
            segments = combined.split("\n")
            for i, seg in enumerate(segments):
                is_last = i == len(segments) - 1
                if seg:
                    _pt_print(_PT_ANSI(seg))
                elif not is_last:
                    _pt_print(_PT_ANSI(""))

        try:
            for chunk in self._provider.stream_chat(text):
                if self._state.should_exit:
                    break

                if chunk.type == "text":
                    _text_buf.append(chunk.content)
                    # Eagerly flush when a complete line is ready.
                    if "\n" in chunk.content:
                        _flush_text()

                elif chunk.type == "reasoning":
                    _flush_text()
                    console.print(f"[{dim_color} italic]  ⟨ {_esc(chunk.content.strip())} ⟩[/]")

                elif chunk.type == "tool_start":
                    _flush_text()
                    emoji = tool_emojis.get(chunk.tool_name, "⚙")
                    args_str = str(chunk.tool_input) if chunk.tool_input else ""
                    if len(args_str) > 100:
                        args_str = args_str[:97] + "…"
                    # Use a visible prefix that works across terminals
                    prefix_char = tool_prefix if tool_prefix and tool_prefix.strip() else "┊"
                    console.print(
                        f"[{accent}]▶ {emoji} {_esc(chunk.tool_name)}[/]"
                        + (f"  [{dim_color}]{_esc(args_str)}[/]" if args_str else "")
                    )

                elif chunk.type == "tool_result":
                    result_str = str(chunk.tool_result) if chunk.tool_result is not None else ""
                    lines = result_str.splitlines()
                    shown = lines[:10]
                    for line in shown:
                        console.print(f"  [{dim_color}]┊ {_esc(line)}[/]")
                    if len(lines) > 10:
                        console.print(f"  [{dim_color}]┊ … ({len(lines) - 10} more lines)[/]")

                elif chunk.type == "tool_end":
                    console.print()

                elif chunk.type == "error":
                    _flush_text()
                    error_color = _c("ui_error", "#ef5350")
                    console.print(f"[{error_color} bold]{_esc(chunk.content)}[/]")

                elif chunk.type == "done":
                    _flush_text()
                    _pt_print(_PT_ANSI(""))
                    break

                app.invalidate()

        except Exception as exc:
            console.print(f"[red]Error: {exc}[/]")
        finally:
            self._state.agent_running = False
            try:
                self._state.agent_info = self._provider.get_info()
            except Exception:
                pass
            app.invalidate()
