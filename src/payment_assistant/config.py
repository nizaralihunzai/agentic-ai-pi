"""Application settings loaded from environment variables.

The Claude model is configured here and nowhere else. API keys are deliberately
not read here: the Anthropic SDK resolves credentials itself, which keeps
secrets out of our objects and logs.
"""

import os
from dataclasses import dataclass

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"
DEFAULT_MAX_TOKENS = 16000


@dataclass(frozen=True)
class Settings:
    claude_model: str = DEFAULT_MODEL
    claude_effort: str = DEFAULT_EFFORT
    claude_max_tokens: int = DEFAULT_MAX_TOKENS


def _parse_positive_int(name: str, raw: str) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer, got {raw!r}") from None
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer, got {raw!r}")
    return value


def load_settings() -> Settings:
    """Build Settings from the environment, falling back to defaults."""
    max_tokens_raw = os.getenv("CLAUDE_MAX_TOKENS")
    return Settings(
        claude_model=os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL,
        claude_effort=os.getenv("CLAUDE_EFFORT") or DEFAULT_EFFORT,
        claude_max_tokens=(
            _parse_positive_int("CLAUDE_MAX_TOKENS", max_tokens_raw)
            if max_tokens_raw
            else DEFAULT_MAX_TOKENS
        ),
    )
