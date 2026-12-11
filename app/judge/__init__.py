"""Judge layer: turn one reply into a pass/fail verdict with a reason.

The judge is a separate model from the one being tested. Providers:
    anthropic  (default)  - Claude
    openai                - GPT
    gemini                - Google
    mock                  - keyword rules, no API key, for offline testing
"""

from .base import BaseJudge, JudgeVerdict, build_judge_prompt, parse_verdict
from .providers import create_judge

__all__ = [
    "BaseJudge",
    "JudgeVerdict",
    "build_judge_prompt",
    "parse_verdict",
    "create_judge",
]
