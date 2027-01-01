# Based on Microsoft TaskWeaver (MIT licence). Changed for AskSheet:
# model must be set, key from config or ANTHROPIC_API_KEY, messages are cleaned
# to fit the Claude Messages API, and top_p is only sent when set.
import os
from typing import Any, Dict, Generator, List, Optional

from injector import inject

from asksheet.llm.util import ChatMessageType, clean_json_reply, format_chat_message

from .base import CompletionService, LLMServiceConfig

DEFAULT_STOP_TOKEN: List[str] = ["<EOS>"]
EXAMPLE_MODEL = "claude-sonnet-4-6"


class AnthropicServiceConfig(LLMServiceConfig):
    def _configure(self) -> None:
        self._set_name("anthropic")

        shared_api_key = self.llm_module_config.api_key
        self.api_key = self._get_str(
            "api_key",
            shared_api_key if shared_api_key else os.environ.get("ANTHROPIC_API_KEY", ""),
            required=False,
        )

        shared_model = self.llm_module_config.model
        # Checked when the first request is built, so the engine can start without a model.
        self.model: Optional[str] = self._get_str("model", shared_model, required=False)
        self.max_tokens = self._get_int("max_tokens", 4096)
        self.temperature = self._get_float("temperature", 0)
        self.top_p = self._get_float("top_p", 1)
        self.stop_token = self._get_list("stop_token", DEFAULT_STOP_TOKEN)


def to_claude_messages(messages: List[ChatMessageType]) -> Dict[str, Any]:
    """Turn OpenAI-style messages into Claude's `system` + `messages` form.

    Claude takes the system prompt separately, accepts only `user` and
    `assistant` roles, and needs the conversation to start with a user turn.
    Messages next to each other with the same role are joined.
    """
    system_parts: List[str] = []
    converted: List[Dict[str, str]] = []
    for msg in messages:
        role = msg["role"]
        content = msg["content"] or ""
        if role == "system":
            system_parts.append(content)
            continue
        role = "assistant" if role == "assistant" else "user"
        if converted and converted[-1]["role"] == role:
            converted[-1]["content"] += "\n\n" + content
        else:
            converted.append({"role": role, "content": content})

    if not converted or converted[0]["role"] != "user":
        converted.insert(0, {"role": "user", "content": "Please continue."})

    result: Dict[str, Any] = {"messages": converted}
    if system_parts:
        result["system"] = "\n\n".join(system_parts)
    return result


class AnthropicService(CompletionService):
    @inject
    def __init__(self, config: AnthropicServiceConfig):
        self.config = config
        self._client: Any = None

    @property
    def client(self) -> Any:
        if self._client is None:
            try:
                from anthropic import Anthropic
            except ImportError:
                raise Exception("Package anthropic is required for Claude. Run 'pip install anthropic'.")
            if not self.config.api_key:
                raise ValueError("No API key for Claude. Set `llm.api_key` or the ANTHROPIC_API_KEY environment variable.")
            self._client = Anthropic(api_key=self.config.api_key)
        return self._client

    def build_request(
        self,
        messages: List[ChatMessageType],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        top_p: Optional[float] = None,
        stop: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        if not self.config.model:
            raise ValueError(
                f'Please set `llm.model` for Claude, for example "{EXAMPLE_MODEL}". '
                "Check Anthropic's model list for the current names.",
            )
        request: Dict[str, Any] = {
            "model": self.config.model,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
            "temperature": temperature if temperature is not None else self.config.temperature,
        }
        request.update(to_claude_messages(messages))
        top_p = top_p if top_p is not None else self.config.top_p
        if top_p != 1:
            # Some Claude models refuse temperature and top_p together.
            request.pop("temperature")
            request["top_p"] = top_p
        stop = stop if stop is not None else self.config.stop_token
        stop = [s for s in (stop or []) if s.strip()]
        if stop:
            request["stop_sequences"] = stop
        return request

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
        request = self.build_request(messages, temperature, max_tokens, top_p, stop)
        try:
            # The engine asks for JSON, so the full reply is collected and cleaned
            # (Claude sometimes wraps JSON in ``` fences or adds a sentence before it).
            if stream:
                with self.client.messages.stream(**request) as events:
                    text = "".join(events.text_stream)
            else:
                response = self.client.messages.create(**request)
                text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
            yield format_chat_message("assistant", clean_json_reply(text))
        except Exception as e:
            raise Exception(f"Claude API request failed: {e}")


# Claude has no embedding API. Use `llm.embedding_api_type` = "sentence_transformers" or "openai".
