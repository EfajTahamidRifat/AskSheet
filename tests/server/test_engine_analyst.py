"""Checks for how the real analyst fills in provider settings (no engine start)."""

import pytest

from asksheet.server.analyst import EngineAnalyst, ProviderChoice
from asksheet.server.settings import Settings


def test_server_settings_are_used_by_default(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "server-key")
    a = EngineAnalyst(Settings(provider="deepseek", model="deepseek-v4-flash"))
    r = a.resolve()
    assert (r.provider, r.model, r.api_key) == ("deepseek", "deepseek-v4-flash", "server-key")
    a.check_ready()


def test_user_choice_wins_and_other_provider_needs_own_model(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    a = EngineAnalyst(Settings(provider="deepseek", model="deepseek-v4-flash"))
    r = a.resolve(ProviderChoice(provider="grok", api_key="k"))
    assert r.provider == "grok" and r.model == "" and r.api_key == "k"
    with pytest.raises(ValueError, match="No model"):
        a.check_ready(ProviderChoice(provider="grok", api_key="k"))
    a.check_ready(ProviderChoice(provider="grok", model="grok-4.7", api_key="k"))


def test_missing_key_message_names_the_variable(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    a = EngineAnalyst(Settings(provider="anthropic", model="c"))
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        a.check_ready()


def test_unknown_provider():
    with pytest.raises(ValueError, match="Unknown provider"):
        EngineAnalyst(Settings()).resolve(ProviderChoice(provider="ollama"))
