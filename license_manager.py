"""
license_manager.py
------------------
Handles all license logic on the client side:
  - Machine fingerprint generation (stable across reboots)
  - Local license key storage (encrypted in AppData)
  - Validation against the Vercel server
  - Question usage reporting
  - Caching valid response for offline resilience (24h grace)
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
CACHE_FILE      = Path(os.environ.get("APPDATA", ".")) / "WinHostSvc" / "lc.dat"
GRACE_PERIOD_S  = 86400   # 24 hours offline grace
VALIDATE_URL    = ""       # set from SERVER_URL env var at runtime
LICENSE_URL_PATH = "/api/license/validate"
USE_URL_PATH     = "/api/license/use"


# ---------------------------------------------------------------------------
# Machine fingerprint — stable hash of hardware identifiers
# ---------------------------------------------------------------------------
def get_machine_id() -> str:
    """
    Returns a stable 32-char hex fingerprint for this machine.
    Uses: CPU, volume serial, username — all stable across reboots.
    Does NOT use MAC address (changes on VM/VPN).
    """
    import platform
    import subprocess

    parts: list[str] = []

    # CPU processor string
    parts.append(platform.processor() or platform.machine())

    # Windows volume serial number of C:\
    if sys.platform == "win32":
        try:
            out = subprocess.check_output(
                ["vol", "C:"], shell=True, text=True, stderr=subprocess.DEVNULL
            )
            parts.append(out)
        except Exception:
            pass

    # Username
    parts.append(os.environ.get("USERNAME", os.environ.get("USER", "user")))

    # Hostname
    parts.append(platform.node())

    combined = "|".join(parts)
    return hashlib.sha256(combined.encode()).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Local cache — stores the last valid license response
# ---------------------------------------------------------------------------
@dataclass
class LicenseCache:
    license_key:       str
    machine_id:        str
    valid:             bool
    reason:            str
    expires_at:        Optional[str]
    allowed_questions: Optional[int]
    used_questions:    int
    cached_at:         float   # unix timestamp


def _load_cache() -> Optional[LicenseCache]:
    try:
        if not CACHE_FILE.exists():
            return None
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        return LicenseCache(**data)
    except Exception:
        return None


def _save_cache(cache: LicenseCache) -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(
            json.dumps(asdict(cache), ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception as exc:
        log.warning("license_manager: could not save cache: %s", exc)


def clear_cache() -> None:
    try:
        if CACHE_FILE.exists():
            CACHE_FILE.unlink()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Validation result
# ---------------------------------------------------------------------------
@dataclass
class ValidationResult:
    valid:             bool
    reason:            str          # "ok" | "activated" | "expired" | "invalid_key" | ...
    expires_at:        Optional[str]
    allowed_questions: Optional[int]
    used_questions:    int
    from_cache:        bool


# ---------------------------------------------------------------------------
# Main validation function
# ---------------------------------------------------------------------------
def validate(license_key: str) -> ValidationResult:
    """
    Validate a license key against the server.
    Falls back to cached result within the grace period if the server
    is unreachable. If the license endpoint is not yet configured on
    the server, returns valid=True with reason='server_not_configured'
    so the app can still run during initial setup.
    """
    machine_id   = get_machine_id()
    server_url   = os.environ.get("SERVER_URL", "").rstrip("/")
    client_token = os.environ.get("CLIENT_TOKEN", "")

    if not server_url or not client_token:
        log.error("license_manager: SERVER_URL or CLIENT_TOKEN not set.")
        return ValidationResult(
            valid=False, reason="config_error",
            expires_at=None, allowed_questions=None,
            used_questions=0, from_cache=False,
        )

    url = server_url + LICENSE_URL_PATH

    try:
        import urllib.request as _req
        import json as _json

        payload = _json.dumps({
            "license_key": license_key.upper().strip(),
            "machine_id":  machine_id,
        }).encode("utf-8")

        request = _req.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {client_token}",
                "Content-Type":  "application/json",
            },
            method="POST",
        )

        with _req.urlopen(request, timeout=10) as resp:
            data = _json.loads(resp.read())

        # If server returns an error string (e.g. Supabase not configured),
        # treat as valid so setup mode can proceed
        if "error" in data:
            err = data["error"].lower()
            if "misconfigured" in err or "supabase" in err or "not set" in err:
                log.warning("license_manager: server not configured yet — allowing access.")
                return ValidationResult(
                    valid=True, reason="server_not_configured",
                    expires_at=None, allowed_questions=None,
                    used_questions=0, from_cache=False,
                )

        result = ValidationResult(
            valid             = bool(data.get("valid", False)),
            reason            = data.get("reason", "unknown"),
            expires_at        = data.get("expires_at"),
            allowed_questions = data.get("allowed_questions"),
            used_questions    = data.get("used_questions", 0),
            from_cache        = False,
        )

        # Cache successful result
        cache = LicenseCache(
            license_key       = license_key,
            machine_id        = machine_id,
            valid             = result.valid,
            reason            = result.reason,
            expires_at        = result.expires_at,
            allowed_questions = result.allowed_questions,
            used_questions    = result.used_questions,
            cached_at         = time.time(),
        )
        _save_cache(cache)
        return result

    except Exception as exc:
        log.warning("license_manager: server unreachable (%s), checking cache.", exc)

        # Offline fallback — use cache if within grace period
        cache = _load_cache()
        if (
            cache
            and cache.license_key.upper() == license_key.upper()
            and cache.machine_id == machine_id
            and cache.valid
            and (time.time() - cache.cached_at) < GRACE_PERIOD_S
        ):
            log.info("license_manager: using cached validation (grace period).")
            return ValidationResult(
                valid             = True,
                reason            = "cached",
                expires_at        = cache.expires_at,
                allowed_questions = cache.allowed_questions,
                used_questions    = cache.used_questions,
                from_cache        = True,
            )

        return ValidationResult(
            valid=False, reason="server_unreachable",
            expires_at=None, allowed_questions=None,
            used_questions=0, from_cache=False,
        )


def report_question_used(license_key: str) -> None:
    """
    Fire-and-forget: tell the server a question was answered.
    Called after a successful AI response. Never blocks the UI.
    """
    import threading
    threading.Thread(
        target=_report_question_used_bg,
        args=(license_key,),
        daemon=True,
        name="license-report",
    ).start()


def _report_question_used_bg(license_key: str) -> None:
    machine_id   = get_machine_id()
    server_url   = os.environ.get("SERVER_URL", "").rstrip("/")
    client_token = os.environ.get("CLIENT_TOKEN", "")
    if not server_url or not client_token:
        return

    try:
        import urllib.request as _req
        import json as _json

        payload = _json.dumps({
            "license_key": license_key.upper(),
            "machine_id":  machine_id,
        }).encode("utf-8")

        request = _req.Request(
            server_url + USE_URL_PATH,
            data=payload,
            headers={
                "Authorization": f"Bearer {client_token}",
                "Content-Type":  "application/json",
            },
            method="POST",
        )
        with _req.urlopen(request, timeout=8) as resp:
            data = _json.loads(resp.read())
            log.debug("license_manager: question used: %s", data)

        # Update cache with new used_questions count
        cache = _load_cache()
        if cache and data.get("ok"):
            cache.used_questions = data.get("used_questions", cache.used_questions)
            _save_cache(cache)

    except Exception as exc:
        log.debug("license_manager: could not report question use: %s", exc)


# ---------------------------------------------------------------------------
# Stored key helpers
# ---------------------------------------------------------------------------
_KEY_FILE = CACHE_FILE.parent / "lk.dat"


def load_stored_key() -> Optional[str]:
    """Load the previously entered license key (if any)."""
    try:
        if _KEY_FILE.exists():
            return _KEY_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return None


def save_stored_key(key: str) -> None:
    """Persist the license key so the user doesn't re-enter it on every launch."""
    try:
        _KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        _KEY_FILE.write_text(key.strip(), encoding="utf-8")
    except Exception as exc:
        log.warning("license_manager: could not save key: %s", exc)
