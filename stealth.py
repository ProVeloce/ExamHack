"""
stealth.py
----------
Applies WDA_EXCLUDEFROMCAPTURE to the overlay window via ctypes → user32.dll.

After calling apply_capture_exclusion(hwnd), the window will appear as a solid
black / absent region in:
  - Windows Snipping Tool (Win+Shift+S)
  - Win+PrtScn
  - OBS (all capture modes)
  - Any app using BitBlt, Windows.Graphics.Capture, or DWM thumbnail APIs

Requires Windows 10 build 2004 (20H1) or later.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import logging

log = logging.getLogger(__name__)

# WDA_NONE              = 0x00000000  (default — visible in captures)
# WDA_MONITOR           = 0x00000001  (content only shown on physical monitor)
# WDA_EXCLUDEFROMCAPTURE = 0x00000011 (window absent from all captures, Win10 2004+)
WDA_EXCLUDEFROMCAPTURE = 0x00000011
WDA_NONE               = 0x00000000


def _get_user32():
    """Return a ctypes handle to user32.dll with SetWindowDisplayAffinity typed."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetWindowDisplayAffinity.restype  = ctypes.wintypes.BOOL
    user32.SetWindowDisplayAffinity.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.wintypes.DWORD,
    ]
    return user32


def apply_capture_exclusion(hwnd: int) -> bool:
    """
    Make the window invisible to all screen-capture tools.

    Parameters
    ----------
    hwnd : int
        Native window handle (from QWidget.winId() cast to int).

    Returns
    -------
    bool
        True on success, False if the API call failed (e.g. older Windows).
    """
    if sys.platform != "win32":
        log.warning("stealth: WDA_EXCLUDEFROMCAPTURE is Windows-only — skipped.")
        return False

    try:
        user32 = _get_user32()
        result = user32.SetWindowDisplayAffinity(
            ctypes.wintypes.HWND(hwnd),
            ctypes.wintypes.DWORD(WDA_EXCLUDEFROMCAPTURE),
        )
        if result:
            log.info("stealth: WDA_EXCLUDEFROMCAPTURE applied (hwnd=%d).", hwnd)
            return True
        else:
            err = ctypes.get_last_error()
            log.error("stealth: SetWindowDisplayAffinity failed (error %d).", err)
            return False
    except Exception as exc:
        log.exception("stealth: unexpected error applying capture exclusion: %s", exc)
        return False


def remove_capture_exclusion(hwnd: int) -> bool:
    """Restore default capture behaviour (useful for debugging/screenshots of the overlay)."""
    if sys.platform != "win32":
        return False
    try:
        user32 = _get_user32()
        result = user32.SetWindowDisplayAffinity(
            ctypes.wintypes.HWND(hwnd),
            ctypes.wintypes.DWORD(WDA_NONE),
        )
        return bool(result)
    except Exception:
        return False


def get_hwnd_from_qwidget(widget) -> int:
    """
    Extract the native HWND integer from a QWidget.

    PyQt6 returns winId() as a sip.voidptr; casting via int() gives the HWND.
    """
    return int(widget.winId())
