"""
api/lib/modes/aptitude.py
-------------------------
Handler for APTITUDE mode — CapsLock+A.

Covers:
  - Quantitative aptitude (percentages, profit/loss, ratio, time-work,
    speed-distance, simple/compound interest, ages, averages, mixtures)
  - Number series and pattern recognition
  - Data interpretation (tables, bar charts, pie charts, line graphs)
  - Logical reasoning (syllogisms, blood relations, seating arrangements,
    direction sense, coding-decoding, input-output)
  - Verbal reasoning (analogies, odd-one-out, sentence completion)
  - Clock and calendar problems
  - Permutation, combination, probability

Auto-escalation:
  Multi-step logical puzzles that require deep elimination or chain reasoning
  are automatically escalated to THINKING mode for a more reliable answer.
"""

from __future__ import annotations

import re

from api.lib import openai_client, prompts

# Patterns indicating a problem needs deep multi-step logical reasoning
_DEEP_LOGIC_RE = re.compile(
    r"syllogism|which\s+conclusion|which\s+statement"
    r"|neither\s+.+?\s+nor|either\s+.+?\s+or"
    r"|if\s+.+?\s+then\s+.+?\s+which"
    r"|given\s+the\s+following\s+statements"
    r"|from\s+the\s+above\s+(statements|data|information)"
    r"|which\s+of\s+the\s+following\s+(is|are)\s+(true|false|correct|incorrect)"
    r"|cannot\s+be\s+determined",
    re.IGNORECASE,
)

_LONG_ANSWER_THRESHOLD = 120


def handle(image_b64: str) -> dict:
    """
    Analyse a screenshot in APTITUDE mode.

    Returns
    -------
    dict with keys: answer (str), is_code (bool), mode (str)
    """
    prompt = prompts.get("APTITUDE")
    raw    = openai_client.call(prompt, image_b64)
    text   = openai_client.strip_fences(raw).strip()

    # No question detected
    if text == "NO_QUESTION_FOUND":
        return {
            "answer":  "No aptitude question detected in the screenshot.",
            "is_code": False,
            "mode":    "APTITUDE",
        }

    # Deep logical problem — escalate for more reliable step-by-step resolution
    if len(text) > _LONG_ANSWER_THRESHOLD or _DEEP_LOGIC_RE.search(text):
        from api.lib.modes import thinking
        return thinking.handle(image_b64, origin_mode="APTITUDE")

    return {
        "answer":  text,
        "is_code": False,
        "mode":    "APTITUDE",
    }
