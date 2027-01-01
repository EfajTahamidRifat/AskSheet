"""Checks for the 5 AI providers. No network calls: we only check the requests we build."""

import pytest
from injector import Injector

from asksheet.config.config_mgt import AppConfigSource
from asksheet.llm import LLMApi, SUPPORTED_API_TYPES
from asksheet.llm.anthropic import AnthropicService, to_claude_messages
from asksheet.llm.openai import PROVIDER_PRESETS, OpenAIEmbeddingService, OpenAIService
from asksheet.logging import LoggingModule

MESSAGES = [
    {"role": "system", "content": "You are a data analyst."},
    {"role": "user", "content": "Top 3 products?"},
]


def make_service(service_cls, **config):
    injector = Injector([LoggingModule])
    injector.binder.bind(AppConfigSource, to=AppConfigSource(config=config))
    return injector.create_object(service_cls)


def test_all_five_providers_are_supported():
    assert set(SUPPORTED_API_TYPES) == {"openai", "deepseek", "grok", "groq", "anthropic"}


@pytest.mark.parametrize(
    "api_type,base_url",
    [
        ("openai", "https://api.openai.com/v1"),
        ("deepseek", "https://api.deepseek.com"),
        ("grok", "https://api.x.ai/v1"),
        ("groq", "https://api.groq.com/openai/v1"),
    ],
)
def test_openai_compatible_presets(api_type, base_url):
    svc = make_service(OpenAIService, **{"llm.api_type": api_type, "llm.api_key": "k", "llm.model": "m"})
    assert svc.config.api_base == base_url
    assert svc.config.model == "m"


def test_custom_api_base_overrides_preset():
    svc = make_service(
        OpenAIService,
        **{"llm.api_type": "deepseek", "llm.api_key": "k", "llm.model": "m", "llm.api_base": "http://proxy/v1"},
    )
    assert svc.config.api_base == "http://proxy/v1"


def test_model_is_required():
    grok = make_service(OpenAIService, **{"llm.api_type": "grok", "llm.api_key": "k"})
    with pytest.raises(ValueError, match="llm.model"):
        grok.build_request(MESSAGES, True, None, None, None, None)
    claude = make_service(AnthropicService, **{"llm.api_type": "anthropic", "llm.api_key": "k"})
    with pytest.raises(ValueError, match="llm.model"):
        claude.build_request(MESSAGES)


def test_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-env")
    svc = make_service(OpenAIService, **{"llm.api_type": "deepseek", "llm.model": "m"})
    assert svc.config.api_key == "from-env"


def test_missing_api_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    svc = make_service(OpenAIService, **{"llm.api_type": "grok", "llm.model": "m"})
    with pytest.raises(ValueError, match="XAI_API_KEY"):
        _ = svc.client


def test_openai_request_uses_max_completion_tokens_and_seed():
    svc = make_service(OpenAIService, **{"llm.api_type": "openai", "llm.api_key": "k", "llm.model": "gpt-4.1"})
    req = svc.build_request(MESSAGES, True, None, None, None, None)
    assert req["max_completion_tokens"] == 1024
    assert "max_tokens" not in req
    assert "seed" in req
    assert req["temperature"] == 0
    assert req["response_format"] == {"type": "json_object"}


def test_openai_reasoning_model_skips_temperature():
    svc = make_service(OpenAIService, **{"llm.api_type": "openai", "llm.api_key": "k", "llm.model": "gpt-5"})
    req = svc.build_request(MESSAGES, True, None, None, None, None)
    assert "temperature" not in req
    assert "top_p" not in req


def test_grok_request_has_no_stop_or_seed():
    svc = make_service(OpenAIService, **{"llm.api_type": "grok", "llm.api_key": "k", "llm.model": "grok-4.7"})
    req = svc.build_request(MESSAGES, True, None, None, None, None)
    assert "stop" not in req
    assert "seed" not in req
    assert req["max_tokens"] == 1024


@pytest.mark.parametrize("api_type", ["deepseek", "groq"])
def test_deepseek_and_groq_requests(api_type):
    svc = make_service(OpenAIService, **{"llm.api_type": api_type, "llm.api_key": "k", "llm.model": "m"})
    req = svc.build_request(MESSAGES, False, None, None, None, None)
    assert req["stop"] == ["<EOS>"]
    assert "seed" not in req
    assert "frequency_penalty" not in req
    assert req["stream"] is False


def test_prepare_messages_does_not_change_input():
    svc = make_service(
        OpenAIService,
        **{"llm.api_type": "groq", "llm.api_key": "k", "llm.model": "m", "llm.groq.support_system_role": False},
    )
    original = [dict(m) for m in MESSAGES]
    prepared = svc._prepare_messages(MESSAGES)
    assert prepared[0]["role"] == "user"
    assert MESSAGES == original


def test_claude_messages_are_converted():
    result = to_claude_messages(
        [
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": "hi"},
            {"role": "user", "content": "a"},
            {"role": "user", "content": "b"},
        ],
    )
    assert result["system"] == "sys"
    assert result["messages"][0]["role"] == "user"
    assert result["messages"][-1] == {"role": "user", "content": "a\n\nb"}


def test_claude_request_sends_temperature_not_top_p():
    svc = make_service(AnthropicService, **{"llm.api_type": "anthropic", "llm.api_key": "k", "llm.model": "c"})
    req = svc.build_request(MESSAGES)
    assert req["temperature"] == 0
    assert "top_p" not in req
    assert req["system"] == "You are a data analyst."
    assert req["stop_sequences"] == ["<EOS>"]


def test_llm_api_picks_the_right_service():
    for api_type in PROVIDER_PRESETS:
        injector = Injector([LoggingModule])
        injector.binder.bind(
            AppConfigSource,
            to=AppConfigSource(
                config={
                    "llm.api_type": api_type,
                    "llm.api_key": "k",
                    "llm.model": "m",
                    "llm.embedding_api_type": "openai",
                },
            ),
        )
        assert isinstance(injector.get(LLMApi).completion_service, OpenAIService)


def test_unknown_provider_is_rejected():
    injector = Injector([LoggingModule])
    injector.binder.bind(AppConfigSource, to=AppConfigSource(config={"llm.api_type": "ollama", "llm.model": "m"}))
    with pytest.raises(ValueError, match="not supported"):
        injector.get(LLMApi)


def test_claude_chat_with_openai_embeddings():
    injector = Injector([LoggingModule])
    injector.binder.bind(
        AppConfigSource,
        to=AppConfigSource(
            config={
                "llm.api_type": "anthropic",
                "llm.api_key": "k",
                "llm.model": "c",
                "llm.embedding_api_type": "openai",
            },
        ),
    )
    llm_api = injector.get(LLMApi)
    assert isinstance(llm_api.completion_service, AnthropicService)
    assert isinstance(llm_api.embedding_service, OpenAIEmbeddingService)


def test_openai_embeddings_use_openai_even_when_chatting_with_deepseek(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    svc = make_service(
        OpenAIEmbeddingService,
        **{"llm.api_type": "deepseek", "llm.api_key": "deepseek-key", "llm.model": "m"},
    )
    assert svc.config.api_base == "https://api.openai.com/v1"
    assert svc.config.api_key == "openai-key"
