"""
api/lib/modes/coding.py
-----------------------
Handler for CODING mode — CapsLock+G.

Covers:
  - Implement a function / class from scratch
  - Fix a bug in existing code
  - Complete a partial code snippet
  - Algorithm and data structure problems
  - LeetCode / HackerRank / CodeChef style problems
  - SQL queries
  - Regex problems

Ghost typing is activated on the client when is_code=True is returned.

The coding prompt instructs the model to:
  - Return raw code only (no markdown fences)
  - Use the language the problem specifies (Python default)
  - Solve for optimal time/space complexity
  - Not include test harness or main() runner
"""

from __future__ import annotations

from api.lib import openai_client, prompts


def handle(image_b64: str) -> dict:
    """
    Analyse a screenshot in CODING mode.

    Always sets is_code=True so the client activates ghost typing.

    Returns
    -------
    dict with keys: answer (str), is_code (bool), mode (str)
    """
    prompt = prompts.get("CODING")
    raw    = openai_client.call(
        prompt,
        image_b64,
        # Use "high" detail for coding: test cases often have small
        # text with specific variable names / numbers that must be exact.
        detail="high",
    )
    text = openai_client.strip_fences(raw).strip()

    return {
        "answer":  text,
        "is_code": True,
        "mode":    "CODING",
    }
