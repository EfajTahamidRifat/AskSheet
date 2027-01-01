"""The bridge between the web API and the AskSheet engine.

The API talks to an `Analyst`. The real one (`EngineAnalyst`) runs the engine;
tests use a fake one, so the API can be tested without an AI key.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Tuple

from asksheet.server.settings import Settings

log = logging.getLogger("asksheet.server")

STEP_PREVIEW_CHARS = 2000
MAX_ERROR_CHARS = 400


def failure_message(reason: str) -> str:
    """A clear answer to show when the engine could not finish a question."""
    reason = " ".join(reason.split())[:MAX_ERROR_CHARS]
    return (
        "Sorry, I couldn't finish this question.\n\n"
        f"Reason: `{reason}`\n\n"
        "Try asking again. If it keeps failing, try a stronger model or another provider."
    )
# Files that AI-written code saves (charts, tables) are returned as results.
RESULT_EXTENSIONS = (".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp", ".csv", ".xlsx", ".html", ".pdf", ".json", ".txt")


def snapshot_files(folder: str) -> Dict[str, float]:
    """File name -> modified time for files directly inside `folder`."""
    if not os.path.isdir(folder):
        return {}
    return {
        entry.name: entry.stat().st_mtime
        for entry in os.scandir(folder)
        if entry.is_file() and entry.name.lower().endswith(RESULT_EXTENSIONS)
    }


def new_result_files(before: Dict[str, float], after: Dict[str, float], folder: str, skip: List[str]) -> List[str]:
    """Files created or changed between two snapshots, oldest first, except `skip` names."""
    changed = [name for name, mtime in after.items() if name not in skip and before.get(name) != mtime]
    changed.sort(key=lambda name: after[name])
    return [os.path.join(folder, name) for name in changed]


@dataclass
class AnswerResult:
    """What came back from one question."""

    answer: str
    status: str = "finished"  # "finished" or "failed"
    code: List[str] = field(default_factory=list)
    artifact_paths: List[str] = field(default_factory=list)
    steps: List[Dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class ProviderChoice:
    """Provider settings picked in the web app. Empty fields use the server's settings."""

    provider: str = ""
    model: str = ""
    api_key: str = ""
    api_base: str = ""


class Analyst(Protocol):
    def check_ready(self, choice: Optional[ProviderChoice] = None) -> None:
        """Raise ValueError with a clear message if the analyst cannot answer yet."""

    def start_session(self, choice: Optional[ProviderChoice] = None) -> str:
        """Start an engine session and return its id."""

    def ask(self, session_id: str, question: str, files: List[Tuple[str, str]]) -> AnswerResult:
        """Ask a question. `files` are (name, path) pairs added before this question."""

    def stop_session(self, session_id: str) -> None:
        """Stop an engine session and free its resources."""

    def close(self) -> None:
        """Stop everything."""


def _as_list(content: Any) -> List[str]:
    if isinstance(content, list):
        return [str(c) for c in content]
    if isinstance(content, str) and content:
        return [content]
    return []


def summarize_round(chat_round: Any) -> AnswerResult:
    """Turn an engine Round into an AnswerResult."""
    from asksheet.memory.attachment import AttachmentType

    posts = list(chat_round.post_list)
    code: List[str] = []
    artifacts: List[str] = []
    steps: List[Dict[str, str]] = []

    for post in posts:
        steps.append(
            {
                "from": post.send_from,
                "to": post.send_to,
                "message": (post.message or "")[:STEP_PREVIEW_CHARS],
            },
        )
        for att in post.get_attachment(AttachmentType.reply_content):
            if post.send_from == "CodeInterpreter" and att.content:
                code.append(att.content)
        for att in post.get_attachment(AttachmentType.artifact_paths):
            for path in _as_list(att.content):
                if path not in artifacts:
                    artifacts.append(path)

    user_posts = [p for p in posts if p.send_to == "User"]
    answer = user_posts[-1].message if user_posts else (posts[-1].message if posts else "")
    status = "finished" if getattr(chat_round, "state", "finished") == "finished" else "failed"
    return AnswerResult(answer=answer or "", status=status, code=code, artifact_paths=artifacts, steps=steps)


def safe_artifact_paths(paths: List[str], execution_cwd: str, allowed_root: str) -> List[str]:
    """Keep only real files inside the session folder.

    Relative paths are read from the execution folder. Anything outside
    `allowed_root` is dropped, so AI-written code cannot make the server
    hand out other files on the machine.
    """
    root = os.path.realpath(allowed_root)
    safe: List[str] = []
    for p in paths:
        full = os.path.realpath(p if os.path.isabs(p) else os.path.join(execution_cwd, p))
        if os.path.commonpath([root, full]) == root and os.path.isfile(full) and full not in safe:
            safe.append(full)
    return safe


def key_env_for(provider: str) -> str:
    from asksheet.llm.openai import PROVIDER_PRESETS

    return "ANTHROPIC_API_KEY" if provider == "anthropic" else PROVIDER_PRESETS[provider].api_key_env


class EngineAnalyst:
    """Runs questions through the real AskSheet engine.

    One engine is kept per provider setup, so different sessions can use
    different providers, models or keys.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._apps: Dict[ProviderChoice, Any] = {}
        self._sessions: Dict[str, Any] = {}
        self._lock = threading.Lock()

    def resolve(self, choice: Optional[ProviderChoice] = None) -> ProviderChoice:
        """Fill empty fields from the server settings and environment."""
        from asksheet.llm import SUPPORTED_API_TYPES

        choice = choice or ProviderChoice()
        s = self.settings
        provider = (choice.provider or s.provider).strip().lower()
        if provider not in SUPPORTED_API_TYPES:
            raise ValueError(f"Unknown provider '{provider}'. Choose one of: {', '.join(SUPPORTED_API_TYPES)}.")
        same_provider = provider == s.provider
        model = choice.model.strip() or (s.model if same_provider else "")
        api_base = choice.api_base.strip() or (s.api_base if same_provider else "")
        api_key = choice.api_key.strip() or os.environ.get(key_env_for(provider), "")
        return ProviderChoice(provider=provider, model=model, api_key=api_key, api_base=api_base)

    def check_ready(self, choice: Optional[ProviderChoice] = None) -> None:
        resolved = self.resolve(choice)
        if not resolved.model:
            raise ValueError("No model set. Choose a model name from your provider.")
        if not resolved.api_key:
            raise ValueError(f"No API key. Add your key, or set {key_env_for(resolved.provider)} on the server.")

    def _engine(self, resolved: ProviderChoice) -> Any:
        with self._lock:
            app = self._apps.get(resolved)
            if app is None:
                from asksheet.app import AskSheetApp

                s = self.settings
                config: Dict[str, Any] = {
                    "llm.api_type": resolved.provider,
                    "llm.model": resolved.model,
                    "llm.api_key": resolved.api_key,
                    "execution_service.kernel_mode": s.kernel_mode,
                    "workspace.workspace_path": os.path.abspath(os.path.join(s.data_dir, "engine")),
                }
                if resolved.api_base:
                    config["llm.api_base"] = resolved.api_base
                app = AskSheetApp(app_dir=s.app_dir, config=config)
                self._apps[resolved] = app
            return app

    def start_session(self, choice: Optional[ProviderChoice] = None) -> str:
        self.check_ready(choice)
        session = self._engine(self.resolve(choice)).get_session()
        self._sessions[session.session_id] = session
        return session.session_id

    def ask(self, session_id: str, question: str, files: List[Tuple[str, str]]) -> AnswerResult:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(session_id)
        file_list: Optional[List[Dict[str, Any]]] = [{"name": n, "path": p} for n, p in files] or None
        before = snapshot_files(session.execution_cwd)
        chat_round = session.send_message(question, files=file_list)
        result = summarize_round(chat_round)
        if result.status == "failed":
            reason = getattr(session, "last_error", "") or "unknown error"
            log.warning("Question failed: %s", reason)
            result.answer = failure_message(reason)
        saved = new_result_files(
            before,
            snapshot_files(session.execution_cwd),
            session.execution_cwd,
            skip=[name for name, _ in files],
        )
        result.artifact_paths = safe_artifact_paths(
            result.artifact_paths + saved,
            session.execution_cwd,
            session.workspace,
        )
        return result

    def stop_session(self, session_id: str) -> None:
        session = self._sessions.pop(session_id, None)
        if session is not None:
            session.stop()

    def close(self) -> None:
        for session_id in list(self._sessions):
            self.stop_session(session_id)
        for app in self._apps.values():
            app.stop()
        self._apps.clear()
