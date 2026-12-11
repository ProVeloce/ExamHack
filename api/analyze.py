"""
api/analyze.py
--------------
Vercel Serverless Function — POST /api/analyze

Thin router only. All logic lives in api/lib/:
  auth.py           — bearer token verification
  openai_client.py  — GPT-4o HTTP session
  prompts.py        — all 4 mode prompts
  modes/general.py  — MCQ, T/F, fill-blank, short-answer
  modes/aptitude.py — quantitative + logical reasoning
  modes/coding.py   — programming challenges (ghost typing)
  modes/thinking.py — auto-escalated deep reasoning

Request
-------
POST /api/analyze
Authorization: Bearer <CLIENT_TOKEN>
Content-Type: application/json

{
  "image": "<base64-encoded PNG>",
  "mode":  "general" | "aptitude" | "coding"
}

Response 200
------------
{
  "answer":  "<text or code>",
  "is_code": true | false,
  "mode":    "GENERAL" | "APTITUDE" | "CODING" | "THINKING"
}

Response errors
---------------
401  { "error": "Unauthorized" }
400  { "error": "<description>" }
413  { "error": "Image too large" }
500  { "error": "<description>" }
"""

from __future__ import annotations

import json
import sys
import os
from http.server import BaseHTTPRequestHandler

# ---------------------------------------------------------------------------
# Ensure api/ is on sys.path so "from api.lib import ..." resolves correctly
# when Vercel runs this file directly.
# ---------------------------------------------------------------------------
_api_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _api_root not in sys.path:
    sys.path.insert(0, _api_root)

from api.lib import auth
from api.lib.modes import general, aptitude, coding

# 900 KB base64 — well within gpt-4o's image size limits
_MAX_B64_LEN = 1_400_000

# Allowed mode strings from client → handler map
_HANDLERS = {
    "general":  general.handle,
    "aptitude": aptitude.handle,
    "coding":   coding.handle,
}


# ---------------------------------------------------------------------------
# Vercel serverless handler
# ---------------------------------------------------------------------------
class handler(BaseHTTPRequestHandler):

    # ── POST /api/analyze ────────────────────────────────────────────────────
    def do_POST(self):  # noqa: N802
        # 1. Authenticate
        if not auth.verify(self.headers.get("Authorization", "")):
            self._json(401, {"error": "Unauthorized"})
            return

        # 2. Parse body
        try:
            length = int(self.headers.get("Content-Length", 0))
            body   = json.loads(self.rfile.read(length))
        except Exception:
            self._json(400, {"error": "Invalid JSON body"})
            return

        image_b64 = body.get("image", "").strip()
        mode      = body.get("mode", "general").strip().lower()

        # 3. Validate
        if not image_b64:
            self._json(400, {"error": "Missing 'image' field"})
            return

        if len(image_b64) > _MAX_B64_LEN:
            self._json(413, {"error": "Image too large — resize below 1 MB before sending"})
            return

        if mode not in _HANDLERS:
            self._json(400, {
                "error": f"Unknown mode '{mode}'. Use: general, aptitude, coding"
            })
            return

        # 4. Dispatch to the correct mode handler
        try:
            result = _HANDLERS[mode](image_b64)
            self._json(200, result)
        except Exception as exc:
            self._json(500, {"error": str(exc)[:300]})

    # ── GET /api/analyze — health check ─────────────────────────────────────
    def do_GET(self):  # noqa: N802
        """
        Vercel warm-up / health check.
        The client can hit this on startup to eliminate cold-start latency
        on the first real CapsLock+S press.
        """
        self._json(200, {"status": "ok", "modes": list(_HANDLERS.keys())})

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",             "application/json; charset=utf-8")
        self.send_header("Content-Length",           str(len(body)))
        self.send_header("Cache-Control",            "no-store")
        self.send_header("X-Content-Type-Options",   "nosniff")
        self.send_header("X-Frame-Options",          "DENY")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # noqa: N802
        # Suppress Vercel's default access log — no request data written to logs
        pass
