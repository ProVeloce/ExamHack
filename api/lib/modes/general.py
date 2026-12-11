"""
api/lib/modes/general.py
------------------------
Handler for GENERAL mode — CapsLock+S.

Covers:
  - Multiple choice questions (MCQ)
  - True / False questions
  - Fill-in-the-blank
  - Short-answer / definition questions
  - Diagram-based / image-based questions
  - Mixed assessments with multiple question types on one screen

Auto-escalation:
  If the initial response looks like source code, we re-route to coding mode.
  If the response is long or contains complex reasoning signals, we escalate
  to THINKING mode for a deeper, cleaner answer.
"""

from __future__ import annotations

import re

from api.lib import openai_client, prompts

# Patterns that suggest the AI response is source code
_CODE_RE = re.compile(
    r"\bdef \w+\(|\bclass \w+|\bfor .+? in |\bwhile |\breturn "
    r"|int main\(|public\s+static|#include\s*<|\bimport "
    r"|\bfn \w+\s*\(|\bfunc \w+\s*\("
    r"|\{[^}]{0,400}\}",
    re.DOTALL,
)

# Patterns that suggest the question needs deep multi-step reasoning
_COMPLEX_RE = re.compile(
    r"which\s+of\s+the\s+following|none\s+of\s+the\s+above"
    r"|all\s+of\s+the\s+above|cannot\s+be\s+determined"
    r"|syllogism|given\s+that.{0,80}which"
    r"|statement[s]?\s*[:–—]|assumption[s]?\s*[:–—]"
    r"|conclusion[s]?\s*[:–—]|argument[s]?\s*[:–—]",
    re.IGNORECASE,
)

# A long answer from GENERAL mode usually means a coding/complex problem
_LONG_ANSWER_THRESHOLD = 150


def handle(image_b64: str) -> dict:
    """
    Analyse a screenshot in GENERAL mode.

    Returns
    -------
    dict with keys: answer (str), is_code (bool), mode (str)
    """
    prompt = prompts.get("GENERAL")
    raw    = openai_client.call(prompt, image_b64)
    text   = openai_client.strip_fences(raw).strip()

    # No question detected
    if text == "NO_QUESTION_FOUND":
        return {
            "answer":  "No question detected in the screenshot.",
            "is_code": False,
            "mode":    "GENERAL",
        }

    # Looks like code — escalate silently to coding handler
    if _CODE_RE.search(text):
        from api.lib.modes import coding
        return coding.handle(image_b64)

    # Long or complex answer — escalate to thinking mode for a cleaner result
    if len(text) > _LONG_ANSWER_THRESHOLD or _COMPLEX_RE.search(text):
        from api.lib.modes import thinking
        return thinking.handle(image_b64, origin_mode="GENERAL")

    return {
        "answer":  text,
        "is_code": False,
        "mode":    "GENERAL",
    }
