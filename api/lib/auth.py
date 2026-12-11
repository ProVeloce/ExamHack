"""
api/lib/auth.py
---------------
Bearer token authentication for the /api/analyze endpoint.

The CLIENT_TOKEN is set as a Vercel environment variable — never in code.
Comparison uses hmac.compare_digest to prevent timing-based token extraction.
"""

from __future__ import annotations

import hmac
import os


def _get_expected_token() -> str:
    return os.environ.get("CLIENT_TOKEN", "").strip()


def verify(authorization_header: str) -> bool:
    """
    Verify the Authorization header contains the correct bearer token.

    Parameters
    ----------
    authorization_header : str
        The full value of the Authorization header, e.g.
        "Bearer a3f8c2d1e9b04765..."

    Returns
    -------
    bool
        True if the token is valid. False for any failure (missing,
        malformed, wrong value, or no server token configured).
    """
    expected = _get_expected_token()

    # If no token is configured on the server, reject everything.
    # This prevents accidentally open endpoints during misconfiguration.
    if not expected:
        return False

    if not authorization_header:
        return False

    # Must be "Bearer <token>"
    parts = authorization_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False

    provided = parts[1].strip()
    if not provided:
        return False

    # Constant-time comparison — prevents timing attacks where an attacker
    # measures response latency to brute-force the token character by character.
    return hmac.compare_digest(
        provided.encode("utf-8"),
        expected.encode("utf-8"),
    )
