import io
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlparse, parse_qs
import zipfile

import pytest

import server
from evaluator.validation import Invalid, TASKS, parse


TOOL = dict(id="T1", kind="flat", diameter_mm=10, flute_mm=25, stickout_mm=35, holder_diameter_mm=25)
META = dict(version="0.2", agent="API test", backend="Fixture", human_in_loop=True)
POINTS = [
    dict(tool="T1", mode=mode, xyz=[0, 0, z], axis=[0, 0, 1])
    for mode, z in [("start", 10), ("cut", -14), ("rapid", 10)]
]
ORIGIN = "https://test.hf.space"


def archive(extra=None, *, meta=META, tools=None, moves=POINTS):
    target = io.BytesIO()
    files = {"meta.json": json.dumps(meta), "CAM-009/tools.json": json.dumps([TOOL] if tools is None else tools),
             "CAM-009/motion.jsonl": "\n".join(json.dumps(p) for p in moves)}
    files.update(extra or {})
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in files.items():
            z.writestr(name, value)
    return target.getvalue()


@pytest.fixture
def settings(monkeypatch, tmp_path):
    for key in ["CAMBENCH_MODE", "CAMBENCH_STAGING", "CAMBENCH_SNAPSHOT_DIR", "SPACE_ID", "CAMBENCH_REF_DATASET", "CAMBENCH_ORIGIN", "OAUTH_CLIENT_ID", *server.SECRET_KEYS]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CAMBENCH_REFERENCES", str(tmp_path / "refs"))
    monkeypatch.setenv("CAMBENCH_DATA", str(tmp_path / "data"))
    (tmp_path / "refs").mkdir()
    for tid in TASKS:
        (tmp_path / "refs" / (tid + ".npz")).write_bytes(b"test")
    return tmp_path


def fake_score(data, refs):
    _, tasks = parse(data)
    return {"status": "done", "score": 2.5, "tasks": {tid: {"status": "ok", "score": 25} for tid in tasks}}


def post(client, data=None, **kw):
    return client.post("/api/submit", data=archive() if data is None else data, content_type="application/zip", **kw)


def wait(client, jid, **kw):
    for _ in range(100):
        row = client.get("/api/jobs/" + jid, **kw).json
        if row["status"] not in ("queued", "running"):
            return row
        time.sleep(.025)
    pytest.fail("Worker did not finish")


@pytest.mark.parametrize("data", [
    b"", b"garbage", archive({"../xxx": "bad"}), archive({"agent.py": "unsafe"}),
    archive({"CAM-009/": "bad"}), archive({"CAM-001/tools.json": "[]"}),
    archive({"meta.json": '{"agent":"a","agent":"b"}'}), archive({"CAM-009/motion.jsonl": "1" * 1025}),
    archive(meta={**META, "agent": "<img>"}), archive(meta={**META, "human_in_loop": 1}),
    archive(meta={**META, "score": 100}), archive(meta={**META, "version": ".2"}),
    archive(tools=[{**TOOL, "kind":"ball", "flute_mm":4}]),
    archive(tools=[TOOL, TOOL]), archive(tools=[]), archive(tools=[{**TOOL, "diameter_mm": True}]),
    archive(tools=[{**TOOL, "stickout_mm": 3}]), archive(tools=[{**TOOL, "kind": "drill"}]),
    archive(moves=POINTS[1:]), archive(moves=[POINTS[0]]),
    archive(moves=[*POINTS, {**POINTS[1], "xyz": [0, 0, float("inf")]}]),
    archive(moves=[*POINTS, {**POINTS[1], "xyz": [0, 0, float("nan")]}]),
    archive(moves=[*POINTS, {**POINTS[1], "xyz": [0, 0, 100000]}]),
    archive(moves=[*POINTS, {**POINTS[1], "axis": [1, 0, 0]}]),
    archive(moves=[*POINTS, {**POINTS[1], "tool": "T2"}]),
    archive(moves=[*POINTS, {**POINTS[1], "mode": "move"}]),
    archive(moves=POINTS * 513),
], ids=lambda _: "malformed")
def test_invalid_archive(data):
    with pytest.raises(Invalid):
        parse(data)


def test_archive():
    meta, tasks = parse(archive())
    assert meta == META
    tools, moves = tasks["CAM-009"]
    assert tools == [{**TOOL, "tip_angle_deg": 180}]
    assert moves == POINTS


def test_ball_tool():
    _, tasks = parse(archive(tools=[{**TOOL, "kind": "ball", "flute_mm": 5}]))
    assert tasks["CAM-009"][0][0]["kind"] == "ball"


def test_local_replay_and_restart(settings):
    app = server.create_app(runner=fake_score)
    c = app.test_client()
    assert c.get("/api/status").json["mode"] == "local"
    assert c.get("/").status_code == 200
    assert c.get("/references/CAM-001.npz").status_code == 404
    assert post(c, b"bad").status_code == 400
    assert post(c, headers={"Origin": "https://invalid.invalid"}).status_code == 403
    assert c.post("/api/submit", data=b"bad").status_code == 415
    job = post(c)
    assert job.status_code == 202
    report = wait(c, job.json["id"])
    assert report["score"] == 2.5 and report["ranked"] is False
    assert c.get("/api/leaderboard").json["entries"] == []
    assert server.create_app(runner=fake_score).test_client().get("/api/jobs/" + job.json["id"]).json == report
    assert not list(settings.rglob("*.zip"))


def test_error_does_not_leak_internals(settings):
    def crash(*_):
        raise RuntimeError("SECRET")
    c = server.create_app(runner=crash).test_client()
    row = wait(c, post(c).json["id"])
    assert row["status"] == "error" and "SECRET" not in json.dumps(row)


def test_queue_backpressure(settings):
    gate = threading.Event()
    def slow(*args):
        gate.wait(4)
        return fake_score(*args)
    c = server.create_app(runner=slow).test_client()
    try:
        ids = [post(c).json["id"] for _ in range(5)]
        assert post(c).status_code == 429
    finally:
        gate.set()
    assert wait(c, ids[-1])["status"] == "done"


def test_ranked_no_credentials(settings, monkeypatch):
    monkeypatch.setenv("CAMBENCH_MODE", "ranked")
    with pytest.raises(RuntimeError):
        server.create_app()


def test_ranked(settings, monkeypatch):
    monkeypatch.setenv("CAMBENCH_MODE", "ranked")
    monkeypatch.setenv("CAMBENCH_ORIGIN", ORIGIN)
    monkeypatch.setenv("OAUTH_CLIENT_ID", "test")
    monkeypatch.setenv("CAMBENCH_SECRET", "x" * 32)
    monkeypatch.setattr(server, "_exchange", lambda *_: "secret-user")
    app = server.create_app(runner=fake_score)
    c = app.test_client()
    assert post(c, base_url=ORIGIN).status_code == 401
    params = parse_qs(urlparse(c.get("/login", base_url=ORIGIN).location).query)
    assert params["code_challenge_method"] == ["S256"]
    assert c.get("/login/callback?code=123&state=bad", base_url=ORIGIN).status_code == 400
    state = parse_qs(urlparse(c.get("/login", base_url=ORIGIN).location).query)["state"][0]
    callback = "/login/callback?code=123&state=" + state
    assert c.get(callback, base_url=ORIGIN).status_code == 302
    assert c.get(callback, base_url=ORIGIN).status_code == 400
    csrf = c.get("/api/status", base_url=ORIGIN).json["csrf"]
    assert post(c, base_url=ORIGIN).status_code == 403
    args = dict(base_url=ORIGIN, headers={"Origin": ORIGIN, "X-CSRF": csrf})
    assert post(c, **args).status_code == 400
    args["headers"]["X-CAMBench-Consent"] = "publish"
    for _ in range(3):
        jid = post(c, **args).json["id"]
        assert wait(c, jid, base_url=ORIGIN)["ranked"]
    assert post(c, **args).status_code == 429
    assert app.test_client().get("/api/jobs/"+jid, base_url=ORIGIN).status_code == 404
    board = c.get("/api/leaderboard", base_url=ORIGIN).json["entries"]
    assert len(board) == 1 and set(board[0]) == {"agent", "backend", "score", "human_in_loop", "created"}
    assert "secret-user" not in json.dumps(board)
    assert c.post("/api/logout", **args).status_code == 200
    assert post(c, **args).status_code == 401


@pytest.mark.skipif(not os.getenv("CAMBENCH_TEST_REFS"), reason="Set CAMBENCH_TEST_REFS for independent CPU replay")
def test_real_subprocess():
    result = server.run_replay(archive(), Path(os.environ["CAMBENCH_TEST_REFS"]).resolve())
    assert result["status"] == "done" and len(result["tasks"]) == 10
    assert 0 < result["tasks"]["CAM-009"]["score"] < 100 and 0 < result["score"] < 10
    assert "witness_xyz_mm" not in json.dumps(result)
    rejected = server.run_replay(archive(moves=[POINTS[0]]), Path("."))
    assert rejected["status"] == "invalid"



def test_snapshot_handoff_retention_and_recovery(settings):
    folder = settings / "snapshots"
    folder.mkdir()
    store = server.Store(settings / "first", "test", folder)
    for i in range(3):
        assert store.admit("account", True, META, str(i))
        store.update(str(i), {"status": "done", "score": i})
    assert len(list(folder.iterdir())) == 4
    restored = server.Store(settings / "new", "test", folder)
    assert restored.leaders()[0]["score"] == 2
    assert not restored.admit("account", True, META, "over")
    newest = max(folder.iterdir())
    newest.write_bytes(b"broken")
    assert server.Store(settings / "third", "test", folder).leaders() == restored.leaders()
    for file in folder.iterdir():
        file.write_bytes(b"broken")
    with pytest.raises(server.StorageError):
        server.Store(settings / "fourth", "test", folder)


def test_snapshot_missing(settings, monkeypatch):
    folder = settings / "bucket"
    monkeypatch.setenv("CAMBENCH_SNAPSHOT_DIR", str(folder))
    with pytest.raises(server.StorageError):
        server.create_app(runner=fake_score)
    folder.mkdir()
    monkeypatch.setenv("CAMBENCH_STAGING", "1")
    c = server.create_app(runner=fake_score).test_client()
    assert c.get("/api/status").json["staging"]
    assert b"CAMBench Open" in c.get("/docs/SUBMISSION.md").data
    folder.rename(settings / "removed")
    assert post(c).status_code == 503
    assert not c.get("/api/status").json["ready"]
    assert post(c).status_code == 503


def test_pinned_references(settings, monkeypatch):
    import requests
    monkeypatch.setenv("CAMBENCH_REF_DATASET", "org/refs")
    with pytest.raises(RuntimeError):
        server.load_references(settings)
    monkeypatch.setenv("CAMBENCH_REF_REVISION", "a"*40)
    monkeypatch.setenv("HF_TOKEN", "mock-token")

    class FakeDownload:
        status_code = 200
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def iter_content(self, size):
            yield b"mock"

    def fake_get(url, **kwargs):
        assert url.startswith("https://huggingface.co/datasets/org/refs/resolve/"+"a"*40+"/CAM-")
        assert kwargs["headers"]["Authorization"] == "Bearer mock-token"
        return FakeDownload()
    monkeypatch.setattr(requests, "get", fake_get)
    assert len(list(server.load_references(settings).glob("*.npz"))) == 10
