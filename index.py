"""
index.py
--------
Vercel Python serverless entrypoint.
Vercel auto-detects this as the handler via the `handler` variable.

All logic is in api/lib/ — this file is a thin router only.

POST /api/analyze  or  POST /
  Authorization: Bearer <CLIENT_TOKEN>
  { "image": "<base64 PNG>", "mode": "general"|"aptitude"|"coding" }

GET /
  Health check → { "status": "ok", "modes": [...] }
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so api.lib imports resolve
# ---------------------------------------------------------------------------
_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)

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
        # Auth
        if not auth.verify(self.headers.get("Authorization", "")):
            self._json(401, {"error": "Unauthorized"})
            return

        # Parse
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
