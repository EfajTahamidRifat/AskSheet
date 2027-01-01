import os

import pytest
from injector import Injector

from asksheet.config.config_mgt import AppConfigSource
from asksheet.llm import LLMApi
from asksheet.logging import LoggingModule

IN_GITHUB_ACTIONS = os.getenv("GITHUB_ACTIONS") == "true"


def test_multi_llm():
    app_injector = Injector(
        [LoggingModule],
    )
    app_config = AppConfigSource(
        config={
            "llm.api_type": "openai",
            "llm.api_base": "https://api.openai.com/v1",
            "llm.api_key": "YOUR_API_KEY",
            "llm.model": "gpt-3.5-turbo-1106",
            "llm.response_format": "json_object",
            "llm.embedding_api_type": "openai",
            "app_dir": os.path.dirname(os.path.abspath(__file__)),
            "ext_llms.llm_configs": {
                "llm_A": {
                    "llm.api_type": "openai",
                    "llm.api_base": "https://api.openai.com/v1",
                    "llm.api_key": "YOUR_API_KEY",
                    "llm.model": "gpt-4-1106-preview",
                    "llm.response_format": "json_object",
                },
                "llm_B": {
                    "llm.api_type": "deepseek",
                    "llm.api_key": "YOUR_API_KEY",
                    "llm.model": "deepseek-v4-flash",
                },
                "llm_C": {
                    "llm.api_type": "anthropic",
                    "llm.api_key": "YOUR_API_KEY",
                    "llm.model": "claude-sonnet-4-6",
                },
            },
        },
    )
    app_injector.binder.bind(AppConfigSource, to=app_config)

    llm_api = app_injector.get(LLMApi)

    assert len(llm_api.ext_llms) == 3, "llm list should have 3 items"
    assert "llm_A" in llm_api.ext_llms, "llm_A should be in llm dict"
    assert "llm_B" in llm_api.ext_llms, "llm_B should be in llm dict"
    assert "llm_C" in llm_api.ext_llms, "llm_C should be in llm dict"
