"""
main.py
-------
Entry point — Stealth AI Overlay (PDD Demo).

Hotkeys (global, work regardless of which app has focus):
  CapsLock+S  → capture screen → AI general analysis → display answer
  CapsLock+A  → capture screen → AI aptitude mode   → display answer
  CapsLock+G  → capture screen → AI coding mode     → ghost typing ON
  CapsLock+H  → toggle overlay visibility (hide / unhide)
  Escape      → clear overlay, reset to idle

Startup flow:
  1. Load .env
  2. Show license activation window (glassmorphism UI)
  3. Validate license key against server
  4. If valid → show overlay + register hotkeys
  5. If invalid/expired → show error, stay on license window
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QApplication

# Local modules
from overlay_window  import OverlayWindow
from stealth         import apply_capture_exclusion, get_hwnd_from_qwidget
from capture         import capture_primary_screen
from ai_client       import OverlayClient, AIResult, AnalysisMode
from ghost_typer     import GhostTyper
from hook_manager    import KeyboardHookManager
from license_ui      import LicenseWindow
from license_manager import load_stored_key, validate, report_question_used

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("main")

# ---------------------------------------------------------------------------
# .env loading
# ---------------------------------------------------------------------------
def _load_env() -> None:
    if getattr(sys, "frozen", False):
        bundle_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        env_path = os.path.join(bundle_dir, ".env")
        if os.path.exists(env_path):
            load_dotenv(env_path)
            return
    script_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    env_path = os.path.join(script_dir, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path)
        return
    load_dotenv()

_load_env()

# ---------------------------------------------------------------------------
# App state
# ---------------------------------------------------------------------------
class AppState:
    IDLE     = "idle"
    SCANNING = "scanning"
    SHOWING  = "showing"
    HOOKING  = "hooking"


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------
class OverlayController:
    def __init__(self, window: OverlayWindow, ai: OverlayClient, license_key: str) -> None:
        self.window      = window
        self.signals     = window.signals
        self.ai          = ai
        self.license_key = license_key
        self.state       = AppState.IDLE
        self._lock       = threading.Lock()
        self._executor   = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai")

        self.hook_mgr = KeyboardHookManager(
            on_progress=self._on_hook_progress,
            on_complete=self._on_hook_complete,
        )
        self.ghost = GhostTyper(signals=self.signals, hook_manager=None)

    # ── Hotkey handlers ───────────────────────────────────────────────────────

    def handle_scan_general(self) -> None:
        self._start_scan(AnalysisMode.GENERAL)

    def handle_scan_aptitude(self) -> None:
        self._start_scan(AnalysisMode.APTITUDE)

    def handle_scan_coding(self) -> None:
        self.ghost._hook_manager = self.hook_mgr
        self._start_scan(AnalysisMode.CODING)

    def handle_escape(self) -> None:
        with self._lock:
            self.state = AppState.IDLE
        self.ghost.cancel()
        self.hook_mgr.stop_hook()
        self.ghost._hook_manager = None
        self.signals.reset_ui.emit()

    def handle_toggle_visibility(self) -> None:
        self.signals.toggle_visibility.emit()

    # ── Scan pipeline ─────────────────────────────────────────────────────────

    def _start_scan(self, mode: AnalysisMode) -> None:
        # Re-validate license before every scan
        result = validate(self.license_key)
        if not result.valid:
            # Allow through if server is simply not configured yet
            if result.reason in ("server_not_configured", "server_unreachable", "cached"):
                pass   # allow
            else:
                reason_msg = {
                    "expired":               "License Expired",
                    "suspended":             "License Suspended",
                    "question_limit_reached":"Question limit reached",
                    "machine_mismatch":      "Machine not authorised",
                    "config_error":          "Config error — check .env",
                }.get(result.reason, f"License invalid: {result.reason}")
                self.signals.show_error.emit(reason_msg)
                log.warning("main: scan blocked — %s", result.reason)
                return

        with self._lock:
            if self.state == AppState.SCANNING:
                return
            self.state = AppState.SCANNING

        self.ghost.cancel()
        self.hook_mgr.stop_hook()
        if mode != AnalysisMode.CODING:
            self.ghost._hook_manager = None

        label = {
            AnalysisMode.GENERAL:  "GENERAL",
            AnalysisMode.APTITUDE: "APTITUDE",
            AnalysisMode.CODING:   "CODING",
        }.get(mode, "SCANNING")

        self.signals.set_mode.emit(label)
        self.signals.show_status.emit(f"⬡  {label}…")
        self._executor.submit(self._run_analysis, mode)

    def _run_analysis(self, mode: AnalysisMode) -> None:
        try:
            self.signals.show_status.emit("⬡  CAPTURING…")
            b64 = capture_primary_screen()

            self.signals.show_status.emit("⬡  THINKING…")
            result: AIResult = self.ai.analyze(b64, mode=mode)

            log.info("main: AI done — mode=%s is_code=%s len=%d",
                     result.mode, result.is_code, len(result.text))

            self.signals.set_mode.emit(result.mode)

            # Report question used (fire-and-forget background thread)
            report_question_used(self.license_key)

            with self._lock:
                self.state = AppState.SHOWING

            self.ghost.start_typing(result.text, is_code=result.is_code)

            if result.is_code:
                with self._lock:
                    self.state = AppState.HOOKING

        except Exception as exc:
            log.exception("main: analysis failed: %s", exc)
            with self._lock:
                self.state = AppState.IDLE
            self.signals.show_error.emit(str(exc)[:90])

    # ── Hook callbacks ────────────────────────────────────────────────────────

    def _on_hook_progress(self, done: int, total: int) -> None:
        self.signals.show_progress.emit(done, total)

    def _on_hook_complete(self) -> None:
        with self._lock:
            self.state = AppState.IDLE
        self.ghost._hook_manager = None
        self.signals.show_status.emit("✓ All typed  ·  Ready")


# ---------------------------------------------------------------------------
# Hotkey registration
# ---------------------------------------------------------------------------
def register_hotkeys(controller: OverlayController) -> None:
    try:
        import keyboard as kb
    except ImportError:
        log.error("main: `keyboard` package not found.")
        return

    kb.add_hotkey("caps lock+s", controller.handle_scan_general,       suppress=True)
    kb.add_hotkey("caps lock+a", controller.handle_scan_aptitude,      suppress=True)
    kb.add_hotkey("caps lock+g", controller.handle_scan_coding,        suppress=True)
    kb.add_hotkey("caps lock+h", controller.handle_toggle_visibility,  suppress=True)
    kb.add_hotkey("escape",      controller.handle_escape,             suppress=False)

    log.info("main: hotkeys registered.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("WinHostService")
    app.setOrganizationName("Microsoft")
    app.setOrganizationDomain("microsoft.com")

    # ── License check ─────────────────────────────────────────────────────────
    # If a stored key exists and is valid, go directly to the overlay.
    # If the license server isn't configured yet, also go straight to overlay.
    stored_key  = load_stored_key()
    license_key = None

    if stored_key:
        log.info("main: validating stored key silently…")
        result = validate(stored_key)
        if result.valid:
            license_key = stored_key
            log.info("main: stored key valid (%s).", result.reason)
        elif result.reason in ("server_not_configured", "server_unreachable"):
            # Server not ready — skip license gate so app still opens
            license_key = stored_key
            log.warning("main: license server unavailable (%s) — bypassing gate.", result.reason)
        else:
            log.info("main: stored key invalid (%s) — showing activation UI.", result.reason)

    # Show license window only if no usable key
    if license_key is None:
        lic_win = LicenseWindow()
        accepted_keys: list[str] = []

        def on_accepted(key: str) -> None:
            accepted_keys.append(key)
            lic_win.close()

        lic_win.license_accepted.connect(on_accepted)
        lic_win.show()
        app.exec()

        if not accepted_keys:
            log.info("main: no key entered — exiting.")
            sys.exit(0)

        license_key = accepted_keys[0]
        # Re-create QApplication event loop for the main overlay
        app = QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName("WinHostService")
        app.setOrganizationName("Microsoft")
        app.setOrganizationDomain("microsoft.com")

    # ── Build main overlay ────────────────────────────────────────────────────
    window = OverlayWindow()
    window.show()

    hwnd = get_hwnd_from_qwidget(window)
    ok   = apply_capture_exclusion(hwnd)
    if ok:
        log.info("main: WDA_EXCLUDEFROMCAPTURE applied (HWND=%d).", hwnd)
    else:
        log.warning("main: stealth capture exclusion failed.")

    # ── Build AI client ───────────────────────────────────────────────────────
    try:
        ai = OverlayClient()
    except (ValueError, ImportError) as exc:
        log.error("main: %s", exc)
        window.signals.show_error.emit(str(exc)[:90])
        ai = None  # type: ignore[assignment]

    if ai is not None:
        controller = OverlayController(window, ai, license_key)
        register_hotkeys(controller)
    else:
        log.warning("main: AI client unavailable — hotkeys disabled.")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
