"""
api/license.py
--------------
Vercel Serverless Function — license validation endpoints.

POST /api/license/validate
  Body: { "license_key": "XXXX-XXXX-XXXX-XXXX", "machine_id": "<fingerprint>" }
  Returns: { "valid": true/false, "reason": "...", "expires_at": "...", ... }

POST /api/license/use
  Body: { "license_key": "...", "machine_id": "..." }
  Returns: { "ok": true/false, "used_questions": N, "allowed_questions": N }
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from api.lib import auth
from api.lib.license import validate_license, use_question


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
            self._json(400, {"error": "Invalid JSON"})
            return

        license_key = body.get("license_key", "").strip().upper()
        machine_id  = body.get("machine_id", "").strip()

        if not license_key or not machine_id:
            self._json(400, {"error": "Missing license_key or machine_id"})
            return

        # Route based on path
        path = self.path.rstrip("/")

        if path.endswith("/validate"):
            result = validate_license(license_key, machine_id)
            self._json(200, result)

        elif path.endswith("/use"):
            result = use_question(license_key, machine_id)
            self._json(200, result)

        else:
            self._json(404, {"error": "Unknown license endpoint"})

    def do_GET(self):  # noqa: N802
        self._json(200, {"status": "ok", "endpoint": "license"})

    def _json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",           "application/json; charset=utf-8")
        self.send_header("Content-Length",         str(len(body)))
        self.send_header("Cache-Control",          "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # noqa: N802
        pass
