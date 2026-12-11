"""
api/lib/openai_client.py
------------------------
OpenAI GPT-4o vision client — module-level HTTP session reuse.

The httpx.Client is created once at module import time and reused across
all Vercel function invocations in the same warm container. This eliminates
TCP handshake overhead for every request and gives the fastest possible
response times after the first call.

Speed settings
--------------
  - HTTP/2 multiplexing (http2=True)
  - detail="low" for the image: fastest + cheapest tier, still accurate
    for well-rendered text (which all assessment screenshots are)
  - temperature=0.1: near-deterministic, no wasted token exploration
  - max_tokens=1024: enough for any answer or code solution
  - Connection keep-alive: persists the TCP connection to OpenAI
"""

from __future__ import annotations

import os
from typing import Optional

import httpx

# ── Module-level client — created once, reused across warm invocations ────────
_client: Optional[httpx.Client] = None


def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            base_url="https://api.openai.com",
            http2=True,
            timeout=httpx.Timeout(connect=5.0, read=45.0, write=10.0, pool=5.0),
            limits=httpx.Limits(
                max_keepalive_connections=5,
                max_connections=10,
                keepalive_expiry=30.0,
            ),
            headers={
                "Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', '')}",
                "Content-Type":  "application/json",
            },
        )
    return _client


# ── Public API ────────────────────────────────────────────────────────────────

def call(
    prompt:    str,
    b64_image: str,
    system:    str | None = None,
    model:     str = "gpt-4o",
    detail:    str = "low",
) -> str:
    """
    Make a single GPT-4o vision call and return the response text.

    Parameters
    ----------
    prompt : str
        The user-facing instruction (from prompts.py).
    b64_image : str
        Base64-encoded PNG of the captured screen.
    system : str | None
        Optional system prompt. Used for THINKING mode escalation.
    model : str
        OpenAI model ID. Defaults to gpt-4o.
    detail : str
        Image detail level — "low" (fast, cheap) or "high" (slower, more tokens).
        "low" is sufficient for text-heavy assessment screenshots.

    Returns
    -------
    str
        The raw text response from the model.

    Raises
    ------
    RuntimeError
        If the API call fails or returns an unexpected response.
    """
    messages: list[dict] = []

    if system:
        messages.append({
            "role":    "system",
            "content": system,
        })

    messages.append({
        "role": "user",
        "content": [
            {
                "type": "image_url",
                "image_url": {
                    "url":    f"data:image/png;base64,{b64_image}",
                    "detail": detail,
                },
            },
            {
                "type": "text",
                "text": prompt,
            },
        ],
    })

    try:
        resp = _get_client().post(
            "/v1/chat/completions",
            json={
                "model":       model,
                "messages":    messages,
                "max_tokens":  1024,
                "temperature": 0.1,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return (content or "").strip()

    except httpx.HTTPStatusError as exc:
        body = exc.response.text[:300]
        raise RuntimeError(f"OpenAI API error {exc.response.status_code}: {body}") from exc
    except Exception as exc:
        raise RuntimeError(f"OpenAI call failed: {exc}") from exc


# ── Utility ───────────────────────────────────────────────────────────────────

def strip_fences(text: str) -> str:
    """Remove markdown code fences the model may add despite instructions."""
    import re
    text = re.sub(r"^```[a-zA-Z]*\r?\n?", "", text.strip())
    text = re.sub(r"\r?\n?```$", "", text)
    return text.strip()
