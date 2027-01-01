"""Server settings, read from environment variables.

| Variable                   | Meaning                                              | Default              |
|----------------------------|------------------------------------------------------|----------------------|
| ASKSHEET_PROVIDER          | openai, anthropic, deepseek, grok or groq            | deepseek             |
| ASKSHEET_MODEL             | Model name for that provider (required to ask)       | (none)               |
| ASKSHEET_API_BASE          | Optional custom API address (proxy, OpenRouter, etc.) | provider default     |
| ASKSHEET_KERNEL_MODE       | container (Docker, safer) or local                   | container            |
| ASKSHEET_APP_DIR           | Engine project folder (plugins, examples, config)    | ./project            |
| ASKSHEET_DATA_DIR          | Where uploads, charts and sessions are kept          | ./asksheet-data      |
| ASKSHEET_MAX_UPLOAD_MB     | Largest file allowed                                 | 25                   |
| ASKSHEET_ALLOWED_ORIGINS   | Comma-separated web origins allowed to call the API  | http://localhost:3000|
| ASKSHEET_ALLOW_USER_KEYS   | Let web users pick a provider and paste their own key | true                |
| ASKSHEET_WEB_DIR           | Folder of the built web app to serve at /            | ./web/out            |
| ASKSHEET_SESSION_TTL_MIN   | Close sessions idle for this many minutes            | 60                   |

API keys come from each provider's own variable, for example DEEPSEEK_API_KEY.
"""

import os
from dataclasses import dataclass, field
from typing import List

ALLOWED_EXTENSIONS = (".csv", ".tsv", ".xlsx", ".xls", ".json")


def _list(value: str) -> List[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass
class Settings:
    provider: str = "deepseek"
    model: str = ""
    api_base: str = ""
    kernel_mode: str = "container"
    app_dir: str = "./project"
    data_dir: str = "./asksheet-data"
    max_upload_mb: int = 25
    allowed_origins: List[str] = field(default_factory=lambda: ["http://localhost:3000"])
    session_ttl_minutes: int = 60
    allow_user_keys: bool = True
    web_dir: str = "./web/out"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            provider=os.environ.get("ASKSHEET_PROVIDER", "deepseek").strip().lower(),
            model=os.environ.get("ASKSHEET_MODEL", "").strip(),
            api_base=os.environ.get("ASKSHEET_API_BASE", "").strip(),
            kernel_mode=os.environ.get("ASKSHEET_KERNEL_MODE", "container").strip().lower(),
            app_dir=os.environ.get("ASKSHEET_APP_DIR", "./project"),
            data_dir=os.environ.get("ASKSHEET_DATA_DIR", "./asksheet-data"),
            max_upload_mb=int(os.environ.get("ASKSHEET_MAX_UPLOAD_MB", "25")),
            allowed_origins=_list(os.environ.get("ASKSHEET_ALLOWED_ORIGINS", "http://localhost:3000")),
            session_ttl_minutes=int(os.environ.get("ASKSHEET_SESSION_TTL_MIN", "60")),
            allow_user_keys=os.environ.get("ASKSHEET_ALLOW_USER_KEYS", "true").strip().lower() in ("1", "true", "yes"),
            web_dir=os.environ.get("ASKSHEET_WEB_DIR", "./web/out"),
        )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
