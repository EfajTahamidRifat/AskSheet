"""Keeps track of API sessions: uploaded files, questions, answers and charts."""

from __future__ import annotations

import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str, fallback: str = "file") -> str:
    """Strip folders and odd characters from a file name."""
    base = os.path.basename(name.replace("\\", "/")).strip()
    base = SAFE_NAME.sub("_", base).strip("._")
    return base[:120] or fallback


@dataclass
class Exchange:
    question: str
    answer: str
    status: str
    code: List[str]
    artifacts: List[str]
    asked_at: float
    seconds: float


@dataclass
class ApiSession:
    id: str
    engine_session_id: str
    folder: str
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    files: List[str] = field(default_factory=list)
    pending_files: List[Tuple[str, str]] = field(default_factory=list)
    history: List[Exchange] = field(default_factory=list)
    busy: threading.Lock = field(default_factory=threading.Lock)

    @property
    def upload_dir(self) -> str:
        return os.path.join(self.folder, "uploads")

    @property
    def artifact_dir(self) -> str:
        return os.path.join(self.folder, "artifacts")

    def touch(self) -> None:
        self.last_used = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.id,
            "files": list(self.files),
            "history": [exchange_to_dict(self.id, e) for e in self.history],
        }


def artifact_url(session_id: str, name: str) -> str:
    return f"/api/sessions/{session_id}/artifacts/{name}"


def exchange_to_dict(session_id: str, e: Exchange) -> Dict[str, Any]:
    return {
        "question": e.question,
        "answer": e.answer,
        "status": e.status,
        "code": e.code,
        "artifacts": [{"name": a, "url": artifact_url(session_id, a)} for a in e.artifacts],
        "asked_at": e.asked_at,
        "seconds": round(e.seconds, 2),
    }


class SessionStore:
    def __init__(self, data_dir: str):
        self.root = os.path.abspath(os.path.join(data_dir, "sessions"))
        os.makedirs(self.root, exist_ok=True)
        self._sessions: Dict[str, ApiSession] = {}
        self._lock = threading.Lock()

    def create(self, engine_session_id: str) -> ApiSession:
        session_id = uuid.uuid4().hex
        folder = os.path.join(self.root, session_id)
        session = ApiSession(id=session_id, engine_session_id=engine_session_id, folder=folder)
        os.makedirs(session.upload_dir, exist_ok=True)
        os.makedirs(session.artifact_dir, exist_ok=True)
        with self._lock:
            self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Optional[ApiSession]:
        with self._lock:
            return self._sessions.get(session_id)

    def remove(self, session_id: str) -> Optional[ApiSession]:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is not None:
            shutil.rmtree(session.folder, ignore_errors=True)
        return session

    def expired(self, ttl_seconds: float) -> List[ApiSession]:
        now = time.time()
        with self._lock:
            return [s for s in self._sessions.values() if now - s.last_used > ttl_seconds and not s.busy.locked()]

    def all(self) -> List[ApiSession]:
        with self._lock:
            return list(self._sessions.values())

    def save_upload(self, session: ApiSession, name: str, data: bytes) -> str:
        """Save an uploaded file. A second file with the same name replaces the first."""
        name = safe_filename(name)
        path = os.path.join(session.upload_dir, name)
        with open(path, "wb") as f:
            f.write(data)
        session.pending_files = [(n, p) for n, p in session.pending_files if n != name]
        session.pending_files.append((name, path))
        if name not in session.files:
            session.files.append(name)
        return name

    def keep_artifacts(self, session: ApiSession, paths: List[str]) -> List[str]:
        """Copy chart and result files into the session folder and return their names."""
        names: List[str] = []
        for path in paths:
            if not os.path.isfile(path):
                continue
            name = f"{len(session.history) + 1}_{safe_filename(path)}"
            shutil.copyfile(path, os.path.join(session.artifact_dir, name))
            names.append(name)
        return names

    def artifact_path(self, session: ApiSession, name: str) -> Optional[str]:
        if safe_filename(name) != name:
            return None
        path = os.path.join(session.artifact_dir, name)
        return path if os.path.isfile(path) else None
