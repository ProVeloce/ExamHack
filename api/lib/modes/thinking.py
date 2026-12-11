"""
api/lib/modes/thinking.py
-------------------------
Adaptive THINKING mode — auto-escalation only, not a direct client hotkey.

Called by general.py and aptitude.py when they detect a question that needs
deep multi-step reasoning. The system prompt instructs the model to:
  - Reason completely in its internal process
  - Never output reasoning steps or working
  - Return only the final answer(s)

This prevents the model from "showing its work" which wastes tokens and adds
noise to the overlay display.

If the thinking response itself looks like code (unusual but possible if a
coding problem was mis-routed through general mode first), it re-routes to
the coding handler.
"""

from __future__ import annotations

import re

from api.lib import openai_client, prompts

_CODE_RE = re.compile(
    r"\bdef \w+\(|\bclass \w+|\bfor .+? in |\bwhile |\breturn "
    r"|int main\(|public\s+static|#include\s*<|\bimport "
    r"|\bfn \w+\s*\(|\bfunc \w+\s*\("
    r"|\{[^}]{0,400}\}",
    re.DOTALL,
)

_SYSTEM_PROMPT = (
    "You are a methodical reasoning engine. "
    "Reason through the problem entirely in your internal process. "
    "Output ONLY the final answer — never show reasoning steps, working, "
    "or intermediate conclusions. "
    "If multiple questions, number your answers. "
    "No explanations whatsoever."
)


def handle(image_b64: str, origin_mode: str = "GENERAL") -> dict:
    """
    Re-analyse a screenshot using deep chain-of-thought reasoning.

    Parameters
    ----------
    image_b64 : str
        Base64-encoded PNG screenshot.
    origin_mode : str
        The mode that triggered this escalation ("GENERAL" or "APTITUDE").
        Used to label the response so the client badge shows "THINKING".

    Returns
    -------
    dict with keys: answer (str), is_code (bool), mode (str)
    """
    prompt = prompts.get("THINKING")
    raw    = openai_client.call(
        prompt,
        image_b64,
        system=_SYSTEM_PROMPT,
    )
    text = openai_client.strip_fences(raw).strip()

    # Unlikely but possible: thinking response is code
    if _CODE_RE.search(text):
        from api.lib.modes import coding
        return coding.handle(image_b64)

    return {
        "answer":  text,
        "is_code": False,
        "mode":    "THINKING",
    }
