"""
capture.py
----------
Full-screen capture using mss.

Because WDA_EXCLUDEFROMCAPTURE is applied to the overlay window before this
runs, mss's output will automatically omit the overlay — no extra logic needed.

Returns the screenshot as a base64-encoded PNG string ready to send to Gemini.
"""

from __future__ import annotations

import base64
import io
import logging

import mss
import mss.tools
from PIL import Image

log = logging.getLogger(__name__)

# Resize the capture to this width before sending to AI.
# Keeps token usage and latency low; Gemini handles 1024-wide images well.
TARGET_WIDTH = 1280


def capture_primary_screen() -> str:
    """
    Capture the primary monitor and return a base64-encoded PNG string.

    The overlay window is automatically excluded because WDA_EXCLUDEFROMCAPTURE
    was applied to it via stealth.py.

    Returns
    -------
    str
        Base64-encoded PNG (no data-URI prefix).

    Raises
    ------
    RuntimeError
        If mss fails to capture.
    """
    with mss.mss() as sct:
        monitor = sct.monitors[1]          # index 0 = all monitors combined, 1 = primary
        raw = sct.grab(monitor)

        # Convert mss ScreenShot → PIL Image
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    # Downscale if wider than TARGET_WIDTH (preserve aspect ratio)
    w, h = img.size
    if w > TARGET_WIDTH:
        new_h = int(h * TARGET_WIDTH / w)
        img = img.resize((TARGET_WIDTH, new_h), Image.LANCZOS)
        log.debug("capture: resized from %dx%d to %dx%d.", w, h, TARGET_WIDTH, new_h)

    # Encode to PNG → base64
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    log.info("capture: screenshot captured (%d bytes base64).", len(b64))
    return b64
