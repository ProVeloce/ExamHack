"""
index.py
--------
Dual-mode entry point:

  1. Vercel serverless (production)
     Vercel runs this file and uses the `handler` class as the HTTP handler.
     Routes POST / → AI analysis    (general / aptitude / coding)
     Routes GET  / → health check

  2. Local run  (python index.py  or  python main.py)
     Detects that it is NOT running inside Vercel and launches the full
     PyQt6 overlay GUI exactly as d:\\PDD\\main.py does.

This means d:\\PDD-Server is a complete, working copy of d:\\PDD.
Run locally:   python index.py
Run on Vercel: deploy → handler class is used automatically
"""

from __future__ import annotations

import os
import sys

# ── Ensure project root is on sys.path ────────────────────────────────────────
_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)

# ── Detect Vercel environment ─────────────────────────────────────────────────
# Vercel sets VERCEL=1 and VERCEL_ENV in every serverless invocation.
_IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


# ── Vercel HTTP handler (only used in production) ─────────────────────────────
if _IS_VERCEL:
    import json
    from http.server import BaseHTTPRequestHandler

    from api.lib import auth
    from api.lib.modes import general, aptitude, coding

    _MAX_B64_LEN = 1_400_000
    _HANDLERS = {
        "general":  general.handle,
        "aptitude": aptitude.handle,
        "coding":   coding.handle,
    }

    class handler(BaseHTTPRequestHandler):

        def do_POST(self):  # noqa: N802
            if not auth.verify(self.headers.get("Authorization", "")):
                self._json(401, {"error": "Unauthorized"})
                return

            try:
                length = int(self.headers.get("Content-Length", 0))
                body   = json.loads(self.rfile.read(length))
            except Exception:
                self._json(400, {"error": "Invalid JSON body"})
                return

            image_b64 = body.get("image", "").strip()
            mode      = body.get("mode", "general").strip().lower()

            if not image_b64:
                self._json(400, {"error": "Missing 'image' field"})
                return
            if len(image_b64) > _MAX_B64_LEN:
                self._json(413, {"error": "Image too large"})
                return
            if mode not in _HANDLERS:
                self._json(400, {"error": f"Unknown mode '{mode}'. Use: general, aptitude, coding"})
                return

            try:
                result = _HANDLERS[mode](image_b64)
                self._json(200, result)
            except Exception as exc:
                self._json(500, {"error": str(exc)[:300]})

        def do_GET(self):  # noqa: N802
            self._json(200, {"status": "ok", "modes": list(_HANDLERS.keys())})

        def _json(self, status: int, data: dict) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type",           "application/json; charset=utf-8")
            self.send_header("Content-Length",         str(len(body)))
            self.send_header("Cache-Control",          "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options",        "DENY")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):  # noqa: N802
            pass


# ── Local GUI launcher ────────────────────────────────────────────────────────
# When run directly (python index.py), launch the full overlay application.
if not _IS_VERCEL and __name__ == "__main__":
    # Import and run exactly the same main() as d:\PDD\main.py
    from main import main
    main()
