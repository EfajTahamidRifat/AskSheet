"""API tests. A fake analyst stands in for the AI, so no API key is needed."""

import os
import threading
from typing import List, Tuple

import pytest
from fastapi.testclient import TestClient

from asksheet.memory import Attachment, Post, Round
from asksheet.memory.attachment import AttachmentType
from asksheet.server.analyst import AnswerResult, new_result_files, safe_artifact_paths, snapshot_files, summarize_round
from asksheet.server.app import create_app
from asksheet.server.settings import Settings

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class FakeAnalyst:
    def __init__(self, tmp_path, ready=True, fail=False):
        self.tmp_path = tmp_path
        self.ready = ready
        self.fail = fail
        self.calls: List[Tuple[str, str, List[Tuple[str, str]]]] = []
        self.started = 0
        self.stopped: List[str] = []
        self.gate = None
        self.choices = []

    def check_ready(self, choice=None):
        if not self.ready:
            raise ValueError("No model set. Set ASKSHEET_MODEL.")

    def start_session(self, choice=None):
        self.check_ready(choice)
        self.started += 1
        self.choices.append(choice)
        return f"engine-{self.started}"

    def ask(self, session_id, question, files):
        if self.gate is not None:
            self.gate.wait(5)
        if self.fail:
            raise RuntimeError("provider down")
        self.calls.append((session_id, question, list(files)))
        chart = self.tmp_path / "chart.png"
        chart.write_bytes(PNG)
        return AnswerResult(
            answer=f"Answer to: {question}",
            code=["df = pd.read_csv('sales.csv')"],
            artifact_paths=[str(chart)],
            steps=[{"from": "Planner", "to": "User", "message": "done"}],
        )

    def stop_session(self, session_id):
        self.stopped.append(session_id)

    def close(self):
        pass


@pytest.fixture
def setup(tmp_path):
    settings = Settings(data_dir=str(tmp_path / "data"), max_upload_mb=1, model="m")
    analyst = FakeAnalyst(tmp_path)
    with TestClient(create_app(settings, analyst)) as client:
        yield client, analyst


def new_session(client):
    res = client.post("/api/sessions")
    assert res.status_code == 201
    return res.json()["session_id"]


def test_health_and_about(setup):
    client, _ = setup
    assert client.get("/api/health").json()["status"] == "ok"
    about = client.get("/api/about").json()
    assert about["author"]["name"] == "Efaj Tahamid Rifat"
    assert about["author"]["email"] == "efajtahamid@gmail.com"
    assert "TaskWeaver" in about["project"]["based_on"]


def test_config_reports_ready(setup):
    client, _ = setup
    data = client.get("/api/config").json()
    assert data["ready"] is True
    assert ".csv" in data["allowed_file_types"]


def test_not_ready_gives_clear_error(tmp_path):
    analyst = FakeAnalyst(tmp_path, ready=False)
    with TestClient(create_app(Settings(data_dir=str(tmp_path / "d")), analyst)) as client:
        cfg = client.get("/api/config").json()
        assert cfg["ready"] is False and "ASKSHEET_MODEL" in cfg["problem"]
        res = client.post("/api/sessions")
        assert res.status_code == 400
        assert "ASKSHEET_MODEL" in res.json()["detail"]


def test_full_flow_upload_ask_chart_report(setup):
    client, analyst = setup
    sid = new_session(client)

    res = client.post(f"/api/sessions/{sid}/files", files=[("files", ("sales.csv", b"a,b\n1,2\n", "text/csv"))])
    assert res.status_code == 200
    assert res.json()["files"] == ["sales.csv"]

    res = client.post(f"/api/sessions/{sid}/ask", json={"question": "Top product?"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["answer"] == "Answer to: Top product?"
    assert data["code"] == ["df = pd.read_csv('sales.csv')"]
    assert data["steps"][0]["from"] == "Planner"
    assert len(data["artifacts"]) == 1

    # the uploaded file goes to the engine with the first question only
    engine_id, question, files = analyst.calls[0]
    assert engine_id == "engine-1"
    assert [name for name, _ in files] == ["sales.csv"]
    client.post(f"/api/sessions/{sid}/ask", json={"question": "And the second?"})
    assert analyst.calls[1][2] == []

    chart = client.get(data["artifacts"][0]["url"])
    assert chart.status_code == 200
    assert chart.content == PNG

    md = client.get(f"/api/sessions/{sid}/report?format=markdown")
    assert md.status_code == 200
    assert "## 1. Top product?" in md.text
    assert "efajtahamid@gmail.com" in md.text

    page = client.get(f"/api/sessions/{sid}/report")
    assert page.status_code == 200
    assert "data:image/png;base64," in page.text

    history = client.get(f"/api/sessions/{sid}").json()["history"]
    assert [h["question"] for h in history] == ["Top product?", "And the second?"]


def test_upload_rules(setup):
    client, _ = setup
    sid = new_session(client)
    bad = client.post(f"/api/sessions/{sid}/files", files=[("files", ("run.sh", b"rm -rf /", "text/plain"))])
    assert bad.status_code == 415
    big = client.post(f"/api/sessions/{sid}/files", files=[("files", ("big.csv", b"x" * (1024 * 1024 + 1), "text/csv"))])
    assert big.status_code == 413
    empty = client.post(f"/api/sessions/{sid}/files", files=[("files", ("e.csv", b"", "text/csv"))])
    assert empty.status_code == 400


def test_upload_name_cannot_escape_folder(setup):
    client, _ = setup
    sid = new_session(client)
    res = client.post(f"/api/sessions/{sid}/files", files=[("files", ("../../evil.csv", b"a\n1\n", "text/csv"))])
    assert res.status_code == 200
    assert res.json()["uploaded"] == ["evil.csv"]


def test_unknown_session_and_artifact(setup):
    client, _ = setup
    assert client.get("/api/sessions/nope").status_code == 404
    sid = new_session(client)
    assert client.get(f"/api/sessions/{sid}/artifacts/..%2F..%2Fsecret").status_code == 404
    assert client.get(f"/api/sessions/{sid}/artifacts/missing.png").status_code == 404


def test_empty_question_is_rejected(setup):
    client, _ = setup
    sid = new_session(client)
    assert client.post(f"/api/sessions/{sid}/ask", json={"question": ""}).status_code == 422
    assert client.post(f"/api/sessions/{sid}/ask", json={"question": "   "}).status_code == 400


def test_provider_failure_returns_502(tmp_path):
    analyst = FakeAnalyst(tmp_path, fail=True)
    with TestClient(create_app(Settings(data_dir=str(tmp_path / "d")), analyst)) as client:
        sid = new_session(client)
        res = client.post(f"/api/sessions/{sid}/ask", json={"question": "hi"})
        assert res.status_code == 502
        assert "provider down" in res.json()["detail"]


def test_second_question_while_busy_gets_409(setup):
    client, analyst = setup
    sid = new_session(client)
    analyst.gate = threading.Event()
    results = {}
    t = threading.Thread(target=lambda: results.setdefault("first", client.post(f"/api/sessions/{sid}/ask", json={"question": "slow"})))
    t.start()
    for _ in range(100):
        if client.app.state.store.get(sid).busy.locked():
            break
        threading.Event().wait(0.02)
    second = client.post(f"/api/sessions/{sid}/ask", json={"question": "again"})
    analyst.gate.set()
    t.join(5)
    assert second.status_code == 409
    assert results["first"].status_code == 200


def test_delete_session_stops_engine(setup):
    client, analyst = setup
    sid = new_session(client)
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert analyst.stopped == ["engine-1"]
    assert client.get(f"/api/sessions/{sid}").status_code == 404


def test_summarize_round_reads_engine_output():
    rnd = Round.create(user_query="Top product?")
    code_post = Post.create(message="ran code", send_from="CodeInterpreter", send_to="Planner")
    code_post.add_attachment(Attachment.create(AttachmentType.reply_content, "print(1)"))
    code_post.add_attachment(Attachment.create(AttachmentType.artifact_paths, ["/tmp/a.png", "/tmp/a.png"]))
    rnd.add_post(code_post)
    rnd.add_post(Post.create(message="Product A sold most.", send_from="Planner", send_to="User"))
    rnd.state = "finished"

    result = summarize_round(rnd)
    assert result.answer == "Product A sold most."
    assert result.code == ["print(1)"]
    assert result.artifact_paths == ["/tmp/a.png"]
    assert result.status == "finished"
    assert [s["from"] for s in result.steps] == ["CodeInterpreter", "Planner"]


def test_safe_artifact_paths_blocks_files_outside_session(tmp_path):
    session = tmp_path / "session"
    cwd = session / "cwd"
    cwd.mkdir(parents=True)
    (cwd / "chart.png").write_bytes(PNG)
    outside = tmp_path / "secret.txt"
    outside.write_text("secret")
    paths = ["chart.png", str(outside), "missing.png", str(cwd / "../../secret.txt")]
    assert safe_artifact_paths(paths, str(cwd), str(session)) == [os.path.realpath(cwd / "chart.png")]


def test_new_result_files_finds_saved_charts(tmp_path):
    (tmp_path / "sales.csv").write_text("a\n1\n")
    (tmp_path / "old.png").write_bytes(PNG)
    before = snapshot_files(str(tmp_path))
    (tmp_path / "chart.png").write_bytes(PNG)
    (tmp_path / "notes.py").write_text("x")  # not a result type
    os.utime(tmp_path / "sales.csv", (1, 1))  # uploaded input changed: still skipped
    after = snapshot_files(str(tmp_path))
    found = new_result_files(before, after, str(tmp_path), skip=["sales.csv"])
    assert found == [str(tmp_path / "chart.png")]


def test_config_lists_all_five_providers(setup):
    client, _ = setup
    data = client.get("/api/config").json()
    assert [p["id"] for p in data["providers"]] == ["openai", "anthropic", "deepseek", "grok", "groq"]
    assert data["allow_user_keys"] is True


def test_session_with_user_provider_choice(setup):
    client, analyst = setup
    res = client.post("/api/sessions", json={"provider": "grok", "model": "grok-4.7", "api_key": "xai-secret"})
    assert res.status_code == 201
    choice = analyst.choices[-1]
    assert (choice.provider, choice.model, choice.api_key) == ("grok", "grok-4.7", "xai-secret")
    assert "xai-secret" not in res.text


def test_user_keys_can_be_turned_off(tmp_path):
    settings = Settings(data_dir=str(tmp_path / "d"), allow_user_keys=False)
    with TestClient(create_app(settings, FakeAnalyst(tmp_path))) as client:
        assert client.post("/api/sessions", json={"api_key": "k"}).status_code == 403
        assert client.post("/api/sessions").status_code == 201


def test_web_app_is_served_when_built(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>AskSheet</h1>")
    settings = Settings(data_dir=str(tmp_path / "d"), web_dir=str(web))
    with TestClient(create_app(settings, FakeAnalyst(tmp_path))) as client:
        assert "AskSheet" in client.get("/").text
        assert client.get("/api/health").json()["status"] == "ok"
