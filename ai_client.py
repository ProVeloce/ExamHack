"""
ai_client.py  — Thin HTTP client
---------------------------------
All AI logic, prompts, and API keys live on the Vercel server.
This file contains ONLY:
  - A server URL  (obfuscated in the .exe via PyInstaller + no plaintext)
  - A client bearer token
  - A simple HTTP POST with the screenshot

Nothing sensitive can be extracted from the compiled exe.
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass, field
from enum import Enum, auto

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Server config — loaded from environment / .env
# NEVER hard-code these values here.
# ---------------------------------------------------------------------------
def _cfg(key: str, fallback: str = "") -> str:
    return os.environ.get(key, fallback).strip()


# ---------------------------------------------------------------------------
# Mode enum  (mirrors server-side modes)
# ---------------------------------------------------------------------------
class AnalysisMode(Enum):
    GENERAL  = auto()
    APTITUDE = auto()
    CODING   = auto()


_MODE_LABEL = {
    AnalysisMode.GENERAL:  "general",
    AnalysisMode.APTITUDE: "aptitude",
    AnalysisMode.CODING:   "coding",
}


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------
@dataclass
class AIResult:
    text:    str
    is_code: bool
    mode:    str = "GENERAL"
    raw:     str = field(default="", repr=False)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
class OverlayClient:
    """
    Sends a screenshot to the Vercel analysis server and returns an AIResult.

    The server URL and client token are read from environment variables at
    runtime — they are stored in the bundled .env file inside the exe and
    are NOT present as plaintext strings in this source file.

    Server env vars required in .env:
        SERVER_URL    = https://your-project.vercel.app/api/analyze
        CLIENT_TOKEN  = <the shared secret token>
    """

    # Request timeout: OpenAI typically responds in 1–3 s.
    # We allow 45 s to handle occasional slow responses.
    _TIMEOUT = 45.0

    def __init__(self) -> None:
        self._url   = _cfg("SERVER_URL")
        self._token = _cfg("CLIENT_TOKEN")

        if not self._url:
            raise ValueError(
                "SERVER_URL is not set. Add it to your .env file.\n"
                "Example: SERVER_URL=https://your-project.vercel.app/api/analyze"
            )
        if not self._token:
            raise ValueError(
                "CLIENT_TOKEN is not set. Add it to your .env file."
            )

        # Build a persistent session for connection reuse (keep-alive)
        try:
            import httpx
            self._session = httpx.Client(
                timeout=self._TIMEOUT,
                http2=True,          # HTTP/2 multiplexing — lower latency
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type":  "application/json",
                    "Accept":        "application/json",
                },
            )
            self._backend = "httpx"
        except ImportError:
            # Fallback to urllib — no keep-alive but always available
            self._session = None
            self._backend = "urllib"

        log.info("ai_client: OverlayClient ready (backend=%s, url=%s)",
                 self._backend, self._url)

    def analyze(self, b64_png: str, mode: AnalysisMode = AnalysisMode.GENERAL) -> AIResult:
        """
        POST the screenshot to the server and return the result.

        Parameters
        ----------
        b64_png : str
            Base64-encoded PNG of the captured screen.
        mode : AnalysisMode
            Which analysis mode to request.
        """
        label = _MODE_LABEL.get(mode, "general")

        import json as _json

        payload = _json.dumps({
            "image": b64_png,
            "mode":  label,
        }).encode("utf-8")

        try:
            if self._backend == "httpx":
                resp = self._session.post(self._url, content=payload)   # type: ignore[union-attr]
                resp.raise_for_status()
                data = resp.json()
            else:
                data = self._urllib_post(payload)

        except Exception as exc:
            log.error("ai_client: server request failed: %s", exc)
            raise RuntimeError(f"Server error: {exc}") from exc

        answer  = data.get("answer", "").strip()
        is_code = bool(data.get("is_code", False))
        srv_mode = data.get("mode", label.upper())

        log.info("ai_client: response — mode=%s is_code=%s len=%d",
                 srv_mode, is_code, len(answer))

        return AIResult(text=answer, is_code=is_code, mode=srv_mode, raw=str(data))

    def _urllib_post(self, payload: bytes) -> dict:
        import json as _json
        import urllib.request as _req

        request = _req.Request(
            self._url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type":  "application/json",
                "Accept":        "application/json",
            },
            method="POST",
        )
        with _req.urlopen(request, timeout=self._TIMEOUT) as resp:
            return _json.loads(resp.read())


# ---------------------------------------------------------------------------
# Backwards-compat alias — main.py imports GeminiClient / OpenAIClient
# ---------------------------------------------------------------------------
GeminiClient  = OverlayClient   # legacy alias
OpenAIClient  = OverlayClient   # legacy alias
