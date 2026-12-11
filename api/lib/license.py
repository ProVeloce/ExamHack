"""
api/lib/license.py
------------------
License validation logic — calls Supabase RPC functions.
Used by api/license.py endpoint.
"""

from __future__ import annotations

import os
import httpx
from typing import Optional

_SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
_SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

# Module-level HTTP client reuse
_client: Optional[httpx.Client] = None

def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            base_url=_SUPABASE_URL,
            headers={
                "apikey":        _SUPABASE_KEY,
                "Authorization": f"Bearer {_SUPABASE_KEY}",
                "Content-Type":  "application/json",
            },
            timeout=10.0,
        )
    return _client


def validate_license(license_key: str, machine_id: str) -> dict:
    """
    Call the Supabase validate_license() RPC function.
    Returns the full result dict from the DB function.
    """
    if not _SUPABASE_URL or not _SUPABASE_KEY:
        return {"valid": False, "reason": "server_misconfigured"}

    try:
        resp = _get_client().post(
            "/rest/v1/rpc/validate_license",
            json={"p_key": license_key, "p_machine_id": machine_id},
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"valid": False, "reason": f"server_error: {exc}"}


def use_question(license_key: str, machine_id: str) -> dict:
    """
    Increment the used_questions counter for a license.
    Call this AFTER a successful AI answer is returned.
    """
    if not _SUPABASE_URL or not _SUPABASE_KEY:
        return {"ok": False, "reason": "server_misconfigured"}

    try:
        resp = _get_client().post(
            "/rest/v1/rpc/use_question",
            json={"p_key": license_key, "p_machine_id": machine_id},
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"ok": False, "reason": f"server_error: {exc}"}
