"""
license_ui.py
-------------
Glassmorphism PyQt6 license key entry window.

Shows on first launch (or when the license is invalid/expired).
The user enters their license key — the app validates it against the server.
If valid: the main overlay starts. If invalid: shows an error message.

Design: dark frosted glass panel, centered, always on top.
"""

from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve,
    QPoint, pyqtSignal, QThread, QObject,
)
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QPainterPath,
    QLinearGradient, QPen,
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QGraphicsDropShadowEffect,
)

from license_manager import validate, save_stored_key, ValidationResult

log = logging.getLogger(__name__)

# ── Colours ───────────────────────────────────────────────────────────────────
BG_OUTER   = QColor(8,  8,  16, 200)
BG_GLASS   = QColor(255, 255, 255, 12)
BORDER_COL = QColor(255, 255, 255, 25)
ACCENT     = QColor(99, 102, 241)       # indigo-500
ACCENT_HOV = QColor(129, 140, 248)      # indigo-400
TEXT_WHITE = QColor(228, 228, 240)
TEXT_DIM   = QColor(100, 100, 120)
ERROR_COL  = QColor(239, 68,  68)       # red-500
SUCCESS_COL = QColor(34, 197, 94)       # green-500


# ── Validation worker ─────────────────────────────────────────────────────────
class ValidateWorker(QObject):
    done = pyqtSignal(object)   # emits ValidationResult

    def __init__(self, key: str) -> None:
        super().__init__()
        self._key = key

    def run(self) -> None:
        result = validate(self._key)
        self.done.emit(result)


# ── License window ────────────────────────────────────────────────────────────
class LicenseWindow(QWidget):
    """
    Signals
    -------
    license_accepted : emitted when a valid key is confirmed.
                       Carries the validated license key string.
    """
    license_accepted = pyqtSignal(str)

    W = 440
    H = 320

    def __init__(self) -> None:
        super().__init__()
        self._thread: QThread | None = None
        self._worker: ValidateWorker | None = None
        self._setup_window()
        self._build_ui()
        self._center()

    # ── Window setup ─────────────────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.W, self.H)

        # Drop shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(60)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 160))
        self.setGraphicsEffect(shadow)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 28)
        root.setSpacing(0)

        # ── Lock icon + title ─────────────────────────────────────────────
        top = QVBoxLayout()
        top.setSpacing(6)

        icon_lbl = QLabel("🔓")
        icon_lbl.setFont(QFont("Segoe UI Emoji", 28))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet("background: transparent;")
        top.addWidget(icon_lbl)

        title = QLabel("License Activation")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {TEXT_WHITE.name()}; background: transparent;")
        top.addWidget(title)

        subtitle = QLabel("Enter your license key to continue")
        subtitle.setFont(QFont("Segoe UI", 9))
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet(f"color: {TEXT_DIM.name()}; background: transparent;")
        top.addWidget(subtitle)

        root.addLayout(top)
        root.addSpacing(22)

        # ── Key input ─────────────────────────────────────────────────────
        self._key_input = QLineEdit()
        self._key_input.setPlaceholderText("XXXX-XXXX-XXXX-XXXX")
        self._key_input.setMaxLength(19)
        self._key_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._key_input.setFont(QFont("Consolas", 14, QFont.Weight.Bold))
        self._key_input.returnPressed.connect(self._on_activate)
        self._key_input.textChanged.connect(self._on_key_changed)
        self._key_input.setStyleSheet(f"""
            QLineEdit {{
                background: rgba(255,255,255,0.08);
                border: 1.5px solid rgba(255,255,255,0.15);
                border-radius: 12px;
                padding: 12px 16px;
                color: {TEXT_WHITE.name()};
                letter-spacing: 2px;
            }}
            QLineEdit:focus {{
                border-color: {ACCENT.name()};
                background: rgba(99,102,241,0.12);
            }}
        """)
        root.addWidget(self._key_input)
        root.addSpacing(10)

        # ── Status label ──────────────────────────────────────────────────
        self._status_lbl = QLabel("")
        self._status_lbl.setFont(QFont("Segoe UI", 8))
        self._status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_lbl.setStyleSheet("background: transparent;")
        self._status_lbl.setMinimumHeight(20)
        root.addWidget(self._status_lbl)
        root.addSpacing(10)

        # ── Activate button ───────────────────────────────────────────────
        self._btn = QPushButton("Activate License")
        self._btn.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
        self._btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn.clicked.connect(self._on_activate)
        self._btn.setStyleSheet(f"""
            QPushButton {{
                background: {ACCENT.name()};
                color: white;
                border: none;
                border-radius: 12px;
                padding: 12px 24px;
            }}
            QPushButton:hover {{ background: {ACCENT_HOV.name()}; }}
            QPushButton:pressed {{ background: rgba(99,102,241,0.7); }}
            QPushButton:disabled {{ background: rgba(99,102,241,0.3); color: rgba(255,255,255,0.4); }}
        """)
        root.addWidget(self._btn)

    def _center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - self.W // 2,
                geo.center().y() - self.H // 2,
            )

    # ── Painting ─────────────────────────────────────────────────────────────

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 20, 20)

        # Gradient background
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(18, 18, 32, 230))
        grad.setColorAt(1.0, QColor(10, 10, 20, 230))

        p.fillPath(path, grad)

        # Glass overlay
        p.fillPath(path, BG_GLASS)

        # Border
        p.setPen(QPen(BORDER_COL, 1.5))
        p.drawPath(path)

        # Top accent line
        accent_path = QPainterPath()
        accent_path.addRoundedRect(0, 0, self.width(), 2, 1, 1)
        p.fillPath(accent_path, ACCENT)

    # ── Key formatting ────────────────────────────────────────────────────────

    def _on_key_changed(self, text: str) -> None:
        # Auto-format: insert dashes every 4 chars
        clean = text.upper().replace("-", "").replace(" ", "")
        clean = clean[:16]
        parts = [clean[i:i+4] for i in range(0, len(clean), 4)]
        formatted = "-".join(parts)

        if formatted != text:
            self._key_input.blockSignals(True)
            self._key_input.setText(formatted)
            self._key_input.setCursorPosition(len(formatted))
            self._key_input.blockSignals(False)

        self._status_lbl.setText("")

    # ── Activation ────────────────────────────────────────────────────────────

    def _on_activate(self) -> None:
        key = self._key_input.text().strip()
        if len(key) != 19:
            self._set_status("Enter a complete 16-character key (XXXX-XXXX-XXXX-XXXX)", error=True)
            return

        self._btn.setEnabled(False)
        self._btn.setText("Validating…")
        self._set_status("Contacting license server…", error=False, dim=True)

        # Run validation on a background thread
        self._thread = QThread()
        self._worker = ValidateWorker(key)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._on_validation_done)
        self._worker.done.connect(self._thread.quit)
        self._thread.start()

    def _on_validation_done(self, result: ValidationResult) -> None:
        self._btn.setEnabled(True)
        self._btn.setText("Activate License")

        if result.valid:
            key = self._key_input.text().strip()
            save_stored_key(key)
            self._set_status("✓ License activated successfully!", error=False)
            QTimer.singleShot(800, lambda: self.license_accepted.emit(key))
        else:
            msg = {
                "invalid_key":           "Invalid license key. Please check and try again.",
                "expired":               "This license has expired.",
                "suspended":             "This license has been suspended. Contact support.",
                "machine_mismatch":      "This license is registered to a different machine.",
                "question_limit_reached":"Question limit reached for this license.",
                "server_unreachable":    "Cannot reach the license server. Check your internet connection.",
                "config_error":          "Client configuration error. Contact support.",
            }.get(result.reason, f"Validation failed: {result.reason}")
            self._set_status(msg, error=True)
            self._shake()

    def _set_status(self, text: str, error: bool = False, dim: bool = False) -> None:
        if error:
            color = ERROR_COL.name()
        elif dim:
            color = TEXT_DIM.name()
        else:
            color = SUCCESS_COL.name()
        self._status_lbl.setStyleSheet(
            f"color: {color}; background: transparent;"
        )
        self._status_lbl.setText(text)

    def _shake(self) -> None:
        """Shake animation on invalid key."""
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(300)
        anim.setEasingCurve(QEasingCurve.Type.OutElastic)
        orig = self.pos()
        anim.setKeyValueAt(0.0, orig)
        anim.setKeyValueAt(0.1, QPoint(orig.x() - 8, orig.y()))
        anim.setKeyValueAt(0.3, QPoint(orig.x() + 8, orig.y()))
        anim.setKeyValueAt(0.5, QPoint(orig.x() - 6, orig.y()))
        anim.setKeyValueAt(0.7, QPoint(orig.x() + 6, orig.y()))
        anim.setKeyValueAt(0.9, QPoint(orig.x() - 2, orig.y()))
        anim.setKeyValueAt(1.0, orig)
        anim.start()


# ── Standalone test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = LicenseWindow()
    win.license_accepted.connect(lambda k: print(f"Accepted: {k}"))
    win.show()
    sys.exit(app.exec())
