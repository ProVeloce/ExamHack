"""
overlay_window.py
-----------------
PyQt6 stealth overlay window — frameless, transparent, always-on-top,
no taskbar/Alt+Tab entry, bottom-left corner.

Hotkey hint (shown in header):
  CapsLock+S  general   CapsLock+A  aptitude
  CapsLock+G  coding    CapsLock+H  hide/show   Esc  clear
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QFont, QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout

log = logging.getLogger(__name__)

# ── Layout constants ──────────────────────────────────────────────────────────
OVERLAY_WIDTH  = 480
OVERLAY_HEIGHT = 240
CORNER_RADIUS  = 14

# ── Colour palette ────────────────────────────────────────────────────────────
BG_COLOR      = QColor(12, 12, 18, 225)
BORDER_COLOR  = QColor(70, 70, 105, 190)
ACCENT_COLOR  = QColor(100, 200, 255)
TEXT_COLOR    = QColor(228, 228, 240)
DIM_COLOR     = QColor(110, 110, 135)
ERROR_COLOR   = QColor(255, 90, 90)
SUCCESS_COLOR = QColor(72, 215, 110)

# Mode badge colours
MODE_COLORS = {
    "GENERAL":  QColor(100, 200, 255),   # cyan
    "APTITUDE": QColor(255, 195,  60),   # amber
    "CODING":   QColor(130, 255, 160),   # green
    "THINKING": QColor(200, 150, 255),   # purple
}

FONT_MONO = "Consolas"
FONT_UI   = "Segoe UI"


# ── Signal bridge ─────────────────────────────────────────────────────────────

class OverlaySignals(QObject):
    show_status       = pyqtSignal(str)
    show_answer       = pyqtSignal(str, bool)   # (text, is_code)
    ghost_tick        = pyqtSignal(str)
    ghost_done        = pyqtSignal()
    show_progress     = pyqtSignal(int, int)    # (done, total)
    reset_ui          = pyqtSignal()
    show_error        = pyqtSignal(str)
    toggle_visibility = pyqtSignal()
    set_mode          = pyqtSignal(str)         # "GENERAL" | "APTITUDE" | "CODING" | …


# ── Main widget ───────────────────────────────────────────────────────────────

class OverlayWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._current_mode = "GENERAL"
        self.signals = OverlaySignals()
        self._connect_signals()
        self._init_ui()
        self._position_bottom_left()

    # ── Window setup ─────────────────────────────────────────────────────────

    def _init_ui(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(OVERLAY_WIDTH, OVERLAY_HEIGHT)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(5)

        # ── Header row ───────────────────────────────────────────────────────
        header = QHBoxLayout()
        header.setSpacing(7)

        self._icon_lbl = QLabel("◈")
        self._icon_lbl.setFont(QFont(FONT_UI, 11))
        self._icon_lbl.setStyleSheet(f"color:{ACCENT_COLOR.name()};background:transparent;")
        header.addWidget(self._icon_lbl)

        self._mode_lbl = QLabel("GENERAL")
        self._mode_lbl.setFont(QFont(FONT_UI, 8, QFont.Weight.Bold))
        self._mode_lbl.setStyleSheet(
            f"color:{ACCENT_COLOR.name()};background:transparent;letter-spacing:1px;"
        )
        header.addWidget(self._mode_lbl)

        self._status_lbl = QLabel("Ready")
        self._status_lbl.setFont(QFont(FONT_UI, 9))
        self._status_lbl.setStyleSheet(f"color:{DIM_COLOR.name()};background:transparent;")
        header.addWidget(self._status_lbl)
        header.addStretch()

        hint = "[⇪+S] general  [⇪+A] aptitude  [⇪+G] coding  [⇪+H] hide  [Esc] clear"
        self._hint_lbl = QLabel(hint)
        self._hint_lbl.setFont(QFont(FONT_UI, 6))
        self._hint_lbl.setStyleSheet(f"color:{DIM_COLOR.name()};background:transparent;")
        header.addWidget(self._hint_lbl)

        outer.addLayout(header)

        # ── Divider ──────────────────────────────────────────────────────────
        div = QLabel()
        div.setFixedHeight(1)
        div.setStyleSheet(f"background:{BORDER_COLOR.name()};")
        outer.addWidget(div)

        # ── Content area ─────────────────────────────────────────────────────
        self._content_lbl = QLabel("")
        self._content_lbl.setFont(QFont(FONT_MONO, 10))
        self._content_lbl.setStyleSheet(
            f"color:{TEXT_COLOR.name()};background:transparent;"
        )
        self._content_lbl.setWordWrap(True)
        self._content_lbl.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self._content_lbl.setMinimumHeight(130)
        outer.addWidget(self._content_lbl)

        # ── Progress row ─────────────────────────────────────────────────────
        prog_row = QHBoxLayout()
        self._progress_lbl = QLabel("")
        self._progress_lbl.setFont(QFont(FONT_UI, 8))
        self._progress_lbl.setStyleSheet(
            f"color:{DIM_COLOR.name()};background:transparent;"
        )
        prog_row.addWidget(self._progress_lbl)
        prog_row.addStretch()
        outer.addLayout(prog_row)

        # ── Cursor blink ─────────────────────────────────────────────────────
        self._cursor_visible = True
        self._cursor_timer   = QTimer(self)
        self._cursor_timer.timeout.connect(self._blink_cursor)
        self._ghost_text = ""
        self._is_code    = False

    def _position_bottom_left(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.left() + 12, geo.bottom() - OVERLAY_HEIGHT - 12)

    # ── Painting ─────────────────────────────────────────────────────────────

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(),
                            CORNER_RADIUS, CORNER_RADIUS)
        p.fillPath(path, BG_COLOR)
        p.setPen(BORDER_COLOR)
        p.drawPath(path)

    # ── Signal connections ───────────────────────────────────────────────────

    def _connect_signals(self) -> None:
        s = self.signals
        s.show_status.connect(self._on_show_status)
        s.show_answer.connect(self._on_show_answer)
        s.ghost_tick.connect(self._on_ghost_tick)
        s.ghost_done.connect(self._on_ghost_done)
        s.show_progress.connect(self._on_show_progress)
        s.reset_ui.connect(self._on_reset)
        s.show_error.connect(self._on_show_error)
        s.toggle_visibility.connect(self._on_toggle_visibility)
        s.set_mode.connect(self._on_set_mode)

    # ── Slots ────────────────────────────────────────────────────────────────

    def _on_set_mode(self, mode: str) -> None:
        self._current_mode = mode.upper()
        col = MODE_COLORS.get(self._current_mode, ACCENT_COLOR)
        self._mode_lbl.setText(self._current_mode)
        self._mode_lbl.setStyleSheet(
            f"color:{col.name()};background:transparent;letter-spacing:1px;"
        )
        self._icon_lbl.setStyleSheet(
            f"color:{col.name()};background:transparent;"
        )

    def _on_show_status(self, text: str) -> None:
        self._status_lbl.setStyleSheet(
            f"color:{ACCENT_COLOR.name()};background:transparent;"
        )
        self._status_lbl.setText(text)
        self._content_lbl.setText("")
        self._progress_lbl.setText("")
        self._cursor_timer.stop()

    def _on_show_answer(self, text: str, is_code: bool) -> None:
        self._is_code    = is_code
        self._ghost_text = ""
        self._status_lbl.setStyleSheet(
            f"color:{DIM_COLOR.name()};background:transparent;"
        )
        self._status_lbl.setText("Answer ↓")
        font = QFont(FONT_MONO, 9) if is_code else QFont(FONT_UI, 11)
        self._content_lbl.setFont(font)
        self._content_lbl.setText("")
        self._cursor_visible = True
        self._cursor_timer.start(530)

    def _on_ghost_tick(self, char: str) -> None:
        self._ghost_text += char
        self._cursor_visible = True
        self._update_content()

    def _on_ghost_done(self) -> None:
        self._cursor_timer.stop()
        self._cursor_visible = False
        self._update_content()
        col = MODE_COLORS.get(self._current_mode, SUCCESS_COLOR)
        self._status_lbl.setStyleSheet(
            f"color:{col.name()};background:transparent;"
        )
        suffix = "  ·  Type to auto-correct" if self._is_code else ""
        self._status_lbl.setText(f"✓ Done{suffix}")

    def _on_show_progress(self, done: int, total: int) -> None:
        pct = int(done / total * 100) if total else 0
        filled = int(pct / 5)
        bar = "█" * filled + "░" * (20 - filled)
        self._progress_lbl.setText(f"[{bar}]  {done}/{total}  ({pct}%)")
        self._progress_lbl.setStyleSheet(
            f"color:{ACCENT_COLOR.name()};background:transparent;"
        )

    def _on_reset(self) -> None:
        self._cursor_timer.stop()
        self._ghost_text = ""
        self._is_code    = False
        self._status_lbl.setStyleSheet(
            f"color:{DIM_COLOR.name()};background:transparent;"
        )
        self._status_lbl.setText("Ready")
        self._content_lbl.setText("")
        self._progress_lbl.setText("")

    def _on_show_error(self, msg: str) -> None:
        self._cursor_timer.stop()
        self._status_lbl.setStyleSheet(
            f"color:{ERROR_COLOR.name()};background:transparent;"
        )
        self._status_lbl.setText(f"⚠ {msg}")
        self._content_lbl.setText("")
        self._progress_lbl.setText("")

    def _on_toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
            log.debug("overlay: hidden via CapsLock+H")
        else:
            self.show()
            from stealth import apply_capture_exclusion, get_hwnd_from_qwidget
            apply_capture_exclusion(get_hwnd_from_qwidget(self))
            log.debug("overlay: shown via CapsLock+H")

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _blink_cursor(self) -> None:
        self._cursor_visible = not self._cursor_visible
        self._update_content()

    def _update_content(self) -> None:
        cursor = "▌" if self._cursor_visible else " "
        self._content_lbl.setText(self._ghost_text + cursor)
