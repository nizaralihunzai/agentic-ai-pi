import pytest

import payment_assistant
from payment_assistant.config import (
    DEFAULT_EFFORT,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    load_settings,
)

ENV_VARS = ("CLAUDE_MODEL", "CLAUDE_EFFORT", "CLAUDE_MAX_TOKENS")


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_package_imports_with_version() -> None:
    assert payment_assistant.__version__


def test_settings_defaults(clean_env: pytest.MonkeyPatch) -> None:
    settings = load_settings()
    assert settings.claude_model == DEFAULT_MODEL
    assert settings.claude_effort == DEFAULT_EFFORT
    assert settings.claude_max_tokens == DEFAULT_MAX_TOKENS


def test_settings_env_overrides(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    clean_env.setenv("CLAUDE_MAX_TOKENS", "4096")
    settings = load_settings()
    assert settings.claude_model == "claude-sonnet-5-5"
    assert settings.claude_max_tokens == 4096


@pytest.mark.parametrize("bad_value", ["abc", "0", "-5"])
def test_invalid_max_tokens_raises(clean_env: pytest.MonkeyPatch, bad_value: str) -> None:
    clean_env.setenv("CLAUDE_MAX_TOKENS", bad_value)
    with pytest.raises(ValueError, match="CLAUDE_MAX_TOKENS"):
        load_settings()
