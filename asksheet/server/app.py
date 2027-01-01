"""AskSheet backend API.

Run it with:  asksheet-server   (or: python -m asksheet.server)
Then open:    http://localhost:8000/docs   for the interactive API docs.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time
from typing import Any, AsyncIterator, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from asksheet import __version__
from asksheet.branding import AUTHOR, PROJECT
from asksheet.server.analyst import Analyst, EngineAnalyst, ProviderChoice, key_env_for
from asksheet.server.report import html_report, markdown_report
from asksheet.server.settings import ALLOWED_EXTENSIONS, Settings
from asksheet.server.store import ApiSession, Exchange, SessionStore, exchange_to_dict, safe_filename

log = logging.getLogger("asksheet.server")

MAX_QUESTION_CHARS = 4000
CLEANUP_EVERY_SECONDS = 60


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=MAX_QUESTION_CHARS)


class StartSessionRequest(BaseModel):
    """All fields are optional. Empty fields use the server's settings."""

    provider: str = Field("", max_length=20)
    model: str = Field("", max_length=200)
    api_key: str = Field("", max_length=500)
    api_base: str = Field("", max_length=300)


def provider_list() -> list:
    from asksheet.llm.anthropic import EXAMPLE_MODEL as CLAUDE_EXAMPLE
    from asksheet.llm.openai import PROVIDER_PRESETS

    items = [
        {"id": pid, "label": p.label, "example_model": p.example_model, "key_env": p.api_key_env}
        for pid, p in PROVIDER_PRESETS.items()
    ]
    items.insert(
        1,
        {"id": "anthropic", "label": "Claude (Anthropic)", "example_model": CLAUDE_EXAMPLE, "key_env": "ANTHROPIC_API_KEY"},
    )
    for item in items:
        item["server_key"] = bool(os.environ.get(key_env_for(item["id"])))
    return items


def create_app(settings: Optional[Settings] = None, analyst: Optional[Analyst] = None) -> FastAPI:
    settings = settings or Settings.from_env()
    analyst = analyst or EngineAnalyst(settings)
    store = SessionStore(settings.data_dir)

    def close_session(session: ApiSession) -> None:
        with contextlib.suppress(Exception):
            analyst.stop_session(session.engine_session_id)
        store.remove(session.id)

    async def cleanup_loop() -> None:
        while True:
            await asyncio.sleep(CLEANUP_EVERY_SECONDS)
            for session in store.expired(settings.session_ttl_minutes * 60):
                log.info("Closing idle session %s", session.id)
                await run_in_threadpool(close_session, session)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            task.cancel()
            for session in store.all():
                close_session(session)
            with contextlib.suppress(Exception):
                analyst.close()

    app = FastAPI(
        title="AskSheet API",
        version=__version__,
        description=f"{PROJECT['tagline']} {PROJECT['based_on']}",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
    )
    app.state.settings = settings
    app.state.store = store
    app.state.analyst = analyst

    def get_session(session_id: str) -> ApiSession:
        session = store.get(session_id)
        if session is None:
            raise HTTPException(404, "Session not found. It may have expired; start a new one.")
        session.touch()
        return session

    # ---------- info ----------

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/api/about")
    def about() -> dict:
        """Shown on the first loading screen."""
        return {"project": PROJECT, "author": AUTHOR, "version": __version__}

    @app.get("/api/config")
    def config() -> dict:
        ready, problem = True, None
        try:
            analyst.check_ready()
        except ValueError as e:
            ready, problem = False, str(e)
        return {
            "provider": settings.provider,
            "model": settings.model or None,
            "kernel_mode": settings.kernel_mode,
            "max_upload_mb": settings.max_upload_mb,
            "allowed_file_types": list(ALLOWED_EXTENSIONS),
            "allow_user_keys": settings.allow_user_keys,
            "providers": provider_list(),
            "ready": ready,
            "problem": problem,
        }

    # ---------- sessions ----------

    @app.post("/api/sessions", status_code=201)
    def start_session(body: Optional[StartSessionRequest] = None) -> dict:
        choice = None
        if body is not None and any([body.provider, body.model, body.api_key, body.api_base]):
            if not settings.allow_user_keys:
                raise HTTPException(403, "This server does not allow choosing a provider or key.")
            choice = ProviderChoice(
                provider=body.provider,
                model=body.model,
                api_key=body.api_key,
                api_base=body.api_base,
            )
        try:
            engine_id = analyst.start_session(choice)
        except ValueError as e:
            raise HTTPException(400, str(e))
        session = store.create(engine_id)
        return session.to_dict()

    @app.get("/api/sessions/{session_id}")
    def read_session(session_id: str) -> dict:
        return get_session(session_id).to_dict()

    @app.delete("/api/sessions/{session_id}", status_code=204)
    def delete_session(session_id: str) -> None:
        close_session(get_session(session_id))

    # ---------- files ----------

    @app.post("/api/sessions/{session_id}/files")
    async def upload_files(session_id: str, files: List[UploadFile] = File(...)) -> dict:
        session = get_session(session_id)
        saved: List[str] = []
        for upload in files:
            name = safe_filename(upload.filename or "")
            if not name.lower().endswith(ALLOWED_EXTENSIONS):
                raise HTTPException(415, f"'{name}' is not supported. Use: {', '.join(ALLOWED_EXTENSIONS)}.")
            data = await upload.read(settings.max_upload_bytes + 1)
            if len(data) > settings.max_upload_bytes:
                raise HTTPException(413, f"'{name}' is larger than {settings.max_upload_mb} MB.")
            if not data:
                raise HTTPException(400, f"'{name}' is empty.")
            saved.append(store.save_upload(session, name, data))
        return {"uploaded": saved, "files": session.files}

    # ---------- questions ----------

    @app.post("/api/sessions/{session_id}/ask")
    def ask(session_id: str, body: AskRequest) -> dict:
        session = get_session(session_id)
        question = body.question.strip()
        if not question:
            raise HTTPException(400, "Please type a question.")
        if not session.busy.acquire(blocking=False):
            raise HTTPException(409, "Still working on the last question. Please wait.")
        try:
            started = time.time()
            files = list(session.pending_files)
            try:
                result = analyst.ask(session.engine_session_id, question, files)
            except KeyError:
                raise HTTPException(404, "The analysis session was closed. Start a new one.")
            except ValueError as e:
                raise HTTPException(400, str(e))
            except Exception as e:  # the engine or the AI provider failed
                log.exception("Question failed")
                raise HTTPException(502, f"The analysis failed: {e}")
            session.pending_files = []
            exchange = Exchange(
                question=question,
                answer=result.answer,
                status=result.status,
                code=result.code,
                artifacts=store.keep_artifacts(session, result.artifact_paths),
                asked_at=started,
                seconds=time.time() - started,
            )
            session.history.append(exchange)
            data: dict[str, Any] = exchange_to_dict(session.id, exchange)
            data["steps"] = result.steps
            return data
        finally:
            session.touch()
            session.busy.release()

    # ---------- results ----------

    @app.get("/api/sessions/{session_id}/artifacts/{name}")
    def artifact(session_id: str, name: str) -> FileResponse:
        session = get_session(session_id)
        path = store.artifact_path(session, name)
        if path is None:
            raise HTTPException(404, "File not found.")
        return FileResponse(path, filename=os.path.basename(path))

    @app.get("/api/sessions/{session_id}/report")
    def report(session_id: str, format: str = "html") -> Any:
        session = get_session(session_id)
        if format == "markdown":
            return PlainTextResponse(
                markdown_report(session),
                media_type="text/markdown",
                headers={"Content-Disposition": "attachment; filename=asksheet-report.md"},
            )
        if format == "html":
            return HTMLResponse(
                html_report(session),
                headers={"Content-Disposition": "attachment; filename=asksheet-report.html"},
            )
        raise HTTPException(400, "Format must be 'html' or 'markdown'.")

    # ---------- web app ----------
    # Serve the built web app (web/out) at "/" so one command runs everything.
    if settings.web_dir and os.path.isfile(os.path.join(settings.web_dir, "index.html")):
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")

    return app
