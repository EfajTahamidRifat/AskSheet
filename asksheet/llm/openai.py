# Based on Microsoft TaskWeaver (MIT licence). Changed for AskSheet:
# one client for every provider that speaks the OpenAI Chat Completions format
# (OpenAI, DeepSeek, Grok by xAI, Groq). Azure login code was removed.
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, Generator, List, Optional

from injector import inject

from asksheet.llm.util import ChatMessageType, clean_json_reply, format_chat_message

from .base import CompletionService, EmbeddingService, LLMServiceConfig

if TYPE_CHECKING:
    from openai import OpenAI

DEFAULT_STOP_TOKEN: List[str] = ["<EOS>"]


@dataclass(frozen=True)
class ProviderPreset:
    """What AskSheet needs to know about one OpenAI-compatible provider."""

    label: str
    api_base: str
    api_key_env: str
    example_model: str
    supports_stop: bool = True
    supports_seed: bool = False


# The model is never guessed: model names change often, so the user always sets
# `llm.model`. `example_model` is only shown in error messages and docs.
PROVIDER_PRESETS: Dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        label="OpenAI",
        api_base="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        example_model="gpt-4.1",
        supports_seed=True,
    ),
    "deepseek": ProviderPreset(
        label="DeepSeek",
        api_base="https://api.deepseek.com",
        api_key_env="DEEPSEEK_API_KEY",
        example_model="deepseek-v4-flash",
    ),
    "grok": ProviderPreset(
        label="Grok (xAI)",
        api_base="https://api.x.ai/v1",
        api_key_env="XAI_API_KEY",
        example_model="grok-4.7",
        # Grok reasoning models reject `stop`, so it is off unless configured.
        supports_stop=False,
    ),
    "groq": ProviderPreset(
        label="Groq",
        api_base="https://api.groq.com/openai/v1",
        api_key_env="GROQ_API_KEY",
        example_model="llama-3.3-70b-versatile",
    ),
}

OPENAI_COMPATIBLE_TYPES = list(PROVIDER_PRESETS.keys())


def _is_openai_reasoning_model(model: str) -> bool:
    """OpenAI reasoning models (o-series, gpt-5) reject temperature/top_p."""
    name = model.lower()
    return name.startswith(("o1", "o3", "o4", "gpt-5"))


class OpenAIServiceConfig(LLMServiceConfig):
    def _configure(self) -> None:
        self.api_type = self.llm_module_config.api_type
        if self.api_type not in PROVIDER_PRESETS:
            raise ValueError(
                f"Invalid API type '{self.api_type}'. "
                f"Choose one of: {', '.join(OPENAI_COMPATIBLE_TYPES)}, anthropic.",
            )
        preset = PROVIDER_PRESETS[self.api_type]
        self.preset = preset

        self._set_name(self.api_type)

        shared_api_base = self.llm_module_config.api_base
        self.api_base = self._get_str(
            "api_base",
            shared_api_base if shared_api_base is not None else preset.api_base,
        )

        shared_api_key = self.llm_module_config.api_key
        self.api_key = self._get_str(
            "api_key",
            shared_api_key if shared_api_key else os.environ.get(preset.api_key_env, ""),
            required=False,
        )

        shared_model = self.llm_module_config.model
        # Checked when the first request is built, so the engine can start without a model.
        self.model: Optional[str] = self._get_str("model", shared_model, required=False)

        shared_embedding_model = self.llm_module_config.embedding_model
        self.embedding_model = self._get_str(
            "embedding_model",
            shared_embedding_model if shared_embedding_model is not None else "text-embedding-3-small",
        )

        self.response_format = self.llm_module_config.response_format

        self.supports_stop = self._get_bool("supports_stop", preset.supports_stop)
        self.supports_seed = self._get_bool("supports_seed", preset.supports_seed)
        self.stop_token = self._get_list("stop_token", DEFAULT_STOP_TOKEN)
        self.temperature = self._get_float("temperature", 0)
        self.max_tokens = self._get_int("max_tokens", 4096)
        self.top_p = self._get_float("top_p", 1)
        self.frequency_penalty = self._get_float("frequency_penalty", 0)
        self.presence_penalty = self._get_float("presence_penalty", 0)
        self.seed = self._get_int("seed", 123456)

        self.require_alternative_roles = self._get_bool("require_alternative_roles", False)
        self.support_system_role = self._get_bool("support_system_role", True)
        self.support_constrained_generation = self._get_bool("support_constrained_generation", False)
        self.json_schema_enforcer = self._get_str("json_schema_enforcer", None, required=False)


class OpenAIService(CompletionService, EmbeddingService):
    @inject
    def __init__(self, config: OpenAIServiceConfig):
        self.config = config
        self.api_type = self.config.api_type
        self._client: Optional[OpenAI] = None

    @property
    def client(self) -> "OpenAI":
        from openai import OpenAI

        if self._client is None:
            if not self.config.api_key:
                raise ValueError(
                    f"No API key for {self.config.preset.label}. Set `llm.api_key` "
                    f"or the {self.config.preset.api_key_env} environment variable.",
                )
            self._client = OpenAI(base_url=self.config.api_base, api_key=self.config.api_key)
        return self._client

    def build_request(
        self,
        messages: List[ChatMessageType],
        stream: bool,
        temperature: Optional[float],
        max_tokens: Optional[int],
        top_p: Optional[float],
        stop: Optional[List[str]],
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Build the keyword arguments for `chat.completions.create`.

        Only parameters the chosen provider accepts are included.
        """
        cfg = self.config
        if not cfg.model:
            raise ValueError(
                f"Please set `llm.model` for {cfg.preset.label}, for example \"{cfg.preset.example_model}\". "
                "Check your provider's model list for the current names.",
            )
        temperature = temperature if temperature is not None else cfg.temperature
        max_tokens = max_tokens if max_tokens is not None else cfg.max_tokens
        top_p = top_p if top_p is not None else cfg.top_p
        stop = stop if stop is not None else cfg.stop_token

        request: Dict[str, Any] = {
            "model": cfg.model,
            "messages": self._prepare_messages(messages),
            "stream": stream,
        }

        reasoning = self.api_type == "openai" and _is_openai_reasoning_model(cfg.model)  # type: ignore
        if self.api_type == "openai":
            # Newer OpenAI models only accept `max_completion_tokens`.
            request["max_completion_tokens"] = max_tokens
        else:
            request["max_tokens"] = max_tokens

        if not reasoning:
            request["temperature"] = temperature
            if top_p != 1:
                request["top_p"] = top_p
        if cfg.frequency_penalty:
            request["frequency_penalty"] = cfg.frequency_penalty
        if cfg.presence_penalty:
            request["presence_penalty"] = cfg.presence_penalty
        if cfg.supports_stop and stop:
            request["stop"] = stop
        if cfg.supports_seed:
            request["seed"] = cfg.seed

        if "tools" in kwargs and "tool_choice" in kwargs:
            request["tools"] = kwargs["tools"]
            request["tool_choice"] = kwargs["tool_choice"]

        response_format = self._response_format(kwargs)
        if response_format is not None:
            request["response_format"] = response_format

        extra_body = self._extra_body(kwargs)
        if extra_body:
            request["extra_body"] = extra_body
        return request

    def _response_format(self, kwargs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if "response_format" in kwargs:
            return kwargs["response_format"]
        if self.config.response_format == "json_object":
            return {"type": "json_object"}
        if self.config.response_format == "json_schema":
            if "json_schema" not in kwargs:
                raise ValueError("JSON schema is required for JSON schema response format")
            return {
                "type": "json_schema",
                "json_schema": {"name": "response", "strict": True, "schema": kwargs["json_schema"]},
            }
        return None

    def _extra_body(self, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        if not self.config.support_constrained_generation:
            return {}
        if "json_schema" not in kwargs:
            raise ValueError("Constrained generation requires a JSON schema")
        if not isinstance(kwargs["json_schema"], dict):
            raise ValueError("JSON schema must be a dictionary")
        if self.config.json_schema_enforcer not in ["outlines", "lm-format-enforcer"]:
            raise ValueError(f"Invalid JSON schema enforcer: {self.config.json_schema_enforcer}")
        return {
            "guided_json": kwargs["json_schema"],
            "guided_decoding_backend": self.config.json_schema_enforcer,
        }

    def _prepare_messages(self, messages: List[ChatMessageType]) -> List[ChatMessageType]:
        """Change `system` to `user` if needed and keep user/assistant turns alternating."""
        prepared: List[ChatMessageType] = []
        for message in messages:
            message = dict(message)  # type: ignore
            if not self.config.support_system_role and message["role"] == "system":
                message["role"] = "user"
            if (
                self.config.require_alternative_roles
                and prepared
                and message["role"] == "user"
                and prepared[-1]["role"] == "user"
            ):
                prepared.append({"role": "assistant", "content": "I get it."})
            prepared.append(message)  # type: ignore
        return prepared

    def chat_completion(
        self,
        messages: List[ChatMessageType],
        stream: bool = True,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        top_p: Optional[float] = None,
        stop: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> Generator[ChatMessageType, None, None]:
        import openai

        label = self.config.preset.label
        request = self.build_request(messages, stream, temperature, max_tokens, top_p, stop, **kwargs)
        expects_json = "response_format" in request and request["response_format"].get("type") in (
            "json_object",
            "json_schema",
        )
        try:
            res: Any = self.client.chat.completions.create(**request)
            if stream and expects_json:
                # Collect the whole reply, then clean it. Some models (for example
                # reasoning models) add <think> blocks or ``` fences around JSON,
                # which would break the engine's JSON reader.
                role_seen: Any = None
                parts: List[str] = []
                for chunk in res:
                    if not chunk.choices or chunk.choices[0].delta is None:
                        continue
                    delta = chunk.choices[0].delta
                    role_seen = delta.role or role_seen
                    parts.append(delta.content or "")
                yield format_chat_message(role_seen or "assistant", clean_json_reply("".join(parts)))
                return
            if stream:
                role: Any = None
                for chunk in res:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if delta is None:
                        continue
                    role = delta.role if delta.role is not None else role
                    content = delta.content if delta.content is not None else ""
                    yield format_chat_message(role or "assistant", content)
                return

            message = res.choices[0].message
            if message is None:
                raise Exception(f"{label} API returned an empty response")
            content = message.content if message.content is not None else ""
            response: ChatMessageType = format_chat_message(
                role=message.role if message.role is not None else "assistant",
                message=clean_json_reply(content) if expects_json else content,
            )
            if message.tool_calls:
                response["role"] = "function"
                response["content"] = json.dumps(
                    [
                        {"name": t.function.name, "arguments": json.loads(t.function.arguments)}
                        for t in message.tool_calls
                    ],
                )
            yield response
        except openai.APITimeoutError as e:
            raise Exception(f"{label} API request timed out: {e}")
        except openai.APIConnectionError as e:
            raise Exception(f"{label} API request failed to connect: {e}")
        except openai.BadRequestError as e:
            raise Exception(f"{label} API request was invalid: {e}")
        except openai.AuthenticationError as e:
            raise Exception(f"{label} API request was not authorized (check your API key): {e}")
        except openai.PermissionDeniedError as e:
            raise Exception(f"{label} API request was not permitted: {e}")
        except openai.RateLimitError as e:
            raise Exception(f"{label} API request exceeded the rate limit: {e}")
        except openai.APIError as e:
            raise Exception(f"{label} API returned an error: {e}")

    def get_embeddings(self, strings: List[str]) -> List[List[float]]:
        results = self.client.embeddings.create(input=strings, model=self.config.embedding_model).data
        return [r.embedding for r in results]


class OpenAIEmbeddingServiceConfig(LLMServiceConfig):
    """Embeddings from OpenAI, separate from the chat provider.

    This lets you chat with Claude, DeepSeek, Grok or Groq and still use
    OpenAI embeddings. Settings live under `llm.openai_embedding.*`.
    """

    def _configure(self) -> None:
        self._set_name("openai_embedding")
        preset = PROVIDER_PRESETS["openai"]
        self.preset = preset
        self.api_base = self._get_str("api_base", preset.api_base)
        shared_key = self.llm_module_config.api_key if self.llm_module_config.api_type == "openai" else None
        self.api_key = self._get_str(
            "api_key",
            shared_key if shared_key else os.environ.get(preset.api_key_env, ""),
            required=False,
        )
        shared_embedding_model = self.llm_module_config.embedding_model
        self.embedding_model = self._get_str(
            "embedding_model",
            shared_embedding_model if shared_embedding_model is not None else "text-embedding-3-small",
        )


class OpenAIEmbeddingService(EmbeddingService):
    @inject
    def __init__(self, config: OpenAIEmbeddingServiceConfig):
        self.config = config
        self._client: Optional[OpenAI] = None

    @property
    def client(self) -> "OpenAI":
        from openai import OpenAI

        if self._client is None:
            if not self.config.api_key:
                raise ValueError(
                    "No API key for OpenAI embeddings. Set `llm.openai_embedding.api_key` "
                    "or the OPENAI_API_KEY environment variable.",
                )
            self._client = OpenAI(base_url=self.config.api_base, api_key=self.config.api_key)
        return self._client

    def get_embeddings(self, strings: List[str]) -> List[List[float]]:
        results = self.client.embeddings.create(input=strings, model=self.config.embedding_model).data
        return [r.embedding for r in results]
