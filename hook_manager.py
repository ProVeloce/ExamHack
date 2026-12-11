"""
hook_manager.py
---------------
Global keyboard hook using the `keyboard` library.

Behaviour when active:
  - Monitors every keypress system-wide (runs in a background thread).
  - Compares each printable keypress against the next expected character
    from the loaded solution buffer.
  - If the pressed key is CORRECT  → passes it through, advances the buffer index.
  - If the pressed key is WRONG    → suppresses it, injects the correct character.
  - When the buffer is exhausted   → deactivates itself, signals completion.

NOTE ON SUPPRESSION
  The `keyboard` library's suppress parameter requires Windows.
  On other platforms the hook will observe-only (no suppression).

NOTE ON RUNNING AS ADMIN
  `keyboard` requires administrator privileges on Windows to install
  low-level hooks.  Run the app via:  python main.py  from an elevated prompt,
  or accept the UAC prompt if the exe is built with a manifest requesting elevation.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

log = logging.getLogger(__name__)

try:
    import keyboard as kb
    _KB_AVAILABLE = True
except ImportError:
    _KB_AVAILABLE = False
    log.warning("hook_manager: `keyboard` package not installed — hook disabled.")


class KeyboardHookManager:
    """
    Manages a suppress-and-replace keyboard hook.

    Lifecycle
    ---------
    1. load_solution(chars)  — load the character buffer before ghost typing.
    2. start_hook()          — activate the hook after ghost typing finishes.
    3. stop_hook()           — deactivate manually (also fires automatically on completion).
    """

    def __init__(
        self,
        on_progress: Callable[[int, int], None] | None = None,
        on_complete: Callable[[], None] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        on_progress : callable(done, total) | None
            Called each time a correct character is typed.
        on_complete : callable() | None
            Called when all characters have been typed correctly.
        """
        self._on_progress = on_progress
        self._on_complete = on_complete

        self._chars:    list[str] = []
        self._index:    int       = 0
        self._active:   bool      = False
        self._lock:     threading.Lock = threading.Lock()
        self._hook_ref  = None          # keyboard library hook handle

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_solution(self, chars: list[str]) -> None:
        """Load a new solution buffer.  Implicitly stops any active hook."""
        self.stop_hook()
        with self._lock:
            self._chars = chars
            self._index = 0
        log.info("hook_manager: solution loaded (%d chars).", len(chars))

    def start_hook(self) -> None:
        """Activate the keyboard hook."""
        if not _KB_AVAILABLE:
            log.warning("hook_manager: keyboard library unavailable — start_hook no-op.")
            return
        if not self._chars:
            log.warning("hook_manager: start_hook called with empty buffer.")
            return
        if self._active:
            return

        self._active = True
        # suppress=True means keypresses are blocked from reaching other apps.
        # The hook callback decides whether to re-send them.
        self._hook_ref = kb.on_press(self._on_keypress, suppress=True)
        log.info("hook_manager: hook active, waiting for %d chars.", len(self._chars))

    def stop_hook(self) -> None:
        """Deactivate the keyboard hook."""
        if not _KB_AVAILABLE:
            return
        self._active = False
        if self._hook_ref is not None:
            try:
                kb.unhook(self._hook_ref)
            except Exception:
                pass
            self._hook_ref = None
        log.info("hook_manager: hook deactivated.")

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def progress(self) -> tuple[int, int]:
        """Returns (typed_so_far, total)."""
        with self._lock:
            return self._index, len(self._chars)

    # ------------------------------------------------------------------
    # Hook callback (runs on keyboard library's background thread)
    # ------------------------------------------------------------------

    def _on_keypress(self, event: "kb.KeyboardEvent") -> bool | None:  # type: ignore[name-defined]
        """
        Called synchronously for every keydown event when the hook is active.

        Return value behaviour (keyboard library):
          - suppress=True on the hook means ALL keys are suppressed by default.
          - We re-send the correct character ourselves via kb.send().
          - Returning False from the callback has no effect when suppress=True;
            the library's suppress logic already ate the event before calling us.

        Strategy:
          1. Ignore modifier keys and special keys — pass them through.
          2. For printable keys: compare against expected char.
             - Correct  → inject it back (so it reaches the focused app).
             - Wrong    → inject the correct char instead (silent correction).
        """
        if not self._active:
            # Re-send everything if we somehow get called after deactivation
            if _KB_AVAILABLE and event.name:
                try:
                    kb.send(event.name)
                except Exception:
                    pass
            return

        name = event.name or ""

        # Pass special / modifier keys through unchanged
        if len(name) != 1:
            if _KB_AVAILABLE:
                try:
                    kb.send(name)
                except Exception:
                    pass
            return

        with self._lock:
            if self._index >= len(self._chars):
                # Buffer exhausted — pass the key through and stop
                if _KB_AVAILABLE:
                    try:
                        kb.send(name)
                    except Exception:
                        pass
                self._active = False
                return

            expected = self._chars[self._index]
            correct  = (name == expected)
            self._index += 1
            done  = self._index
            total = len(self._chars)

        # Send the correct character (either the same one or a replacement)
        if _KB_AVAILABLE:
            try:
                kb.send(expected)
            except Exception:
                pass

        if not correct:
            log.debug(
                "hook_manager: corrected '%s' → '%s' (pos %d/%d).",
                name, expected, done, total,
            )

        # Fire progress callback (from hook thread — caller must be thread-safe)
        if self._on_progress:
            try:
                self._on_progress(done, total)
            except Exception:
                pass

        # Check completion
        if done >= total:
            log.info("hook_manager: solution fully typed — deactivating hook.")
            self._active = False
            if self._hook_ref is not None:
                try:
                    kb.unhook(self._hook_ref)
                except Exception:
                    pass
                self._hook_ref = None
            if self._on_complete:
                try:
                    self._on_complete()
                except Exception:
                    pass
