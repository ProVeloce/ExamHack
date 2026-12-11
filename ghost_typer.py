"""
ghost_typer.py
--------------
Character-by-character reveal animation in the overlay UI.

Ghost typing (keyboard hook) is ONLY armed when is_code=True AND a
hook_manager has been explicitly wired in by the caller (CapsLock+G path).
For GENERAL and APTITUDE modes, hook_manager is None → no keystroke injection.
"""

from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger(__name__)

CHAR_DELAY_MS_NORMAL = 40   # ms between characters — general/aptitude answers
CHAR_DELAY_MS_CODE   = 25   # ms between characters — code (more chars, faster)


class GhostTyper:
    def __init__(self, signals, hook_manager=None) -> None:
        """
        Parameters
        ----------
        signals      : OverlaySignals
        hook_manager : KeyboardHookManager | None
            Provided only for coding mode (CapsLock+G).
            None for general/aptitude — no keystroke injection.
        """
        self._signals      = signals
        self._hook_manager = hook_manager   # may be set/unset externally
        self._cancel_flag  = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Public API ────────────────────────────────────────────────────────────

    def start_typing(self, text: str, is_code: bool = False) -> None:
        """Start a ghost-typing session, cancelling any previous one."""
        self.cancel()
        self._cancel_flag.clear()

        # Arm keyboard hook ONLY for coding mode with an active hook_manager
        if is_code and self._hook_manager is not None:
            self._hook_manager.load_solution(list(text))
            log.info("ghost_typer: keyboard hook armed (%d chars).", len(text))

        self._signals.show_answer.emit(text, is_code)

        delay = CHAR_DELAY_MS_CODE if is_code else CHAR_DELAY_MS_NORMAL

        self._thread = threading.Thread(
            target=self._run,
            args=(text, delay, is_code),
            daemon=True,
            name="ghost-typer",
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel_flag.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    # ── Thread body ───────────────────────────────────────────────────────────

    def _run(self, text: str, delay_ms: int, is_code: bool) -> None:
        delay_s = delay_ms / 1000.0
        for char in text:
            if self._cancel_flag.is_set():
                log.debug("ghost_typer: cancelled.")
                return
            self._signals.ghost_tick.emit(char)
            time.sleep(delay_s)

        if self._cancel_flag.is_set():
            return

        self._signals.ghost_done.emit()
        log.info("ghost_typer: complete.")

        # Activate keystroke hook only when coding + hook_manager present
        if is_code and self._hook_manager is not None:
            self._hook_manager.start_hook()
            log.info("ghost_typer: keyboard hook activated.")
