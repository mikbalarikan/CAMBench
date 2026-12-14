"""CAMBench single-process HTTP server. Runs an isolated replay subprocess per submission."""
from __future__ import annotations

import base64
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
import hmac
import json
import math
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import sqlite3
import tempfile
from functools import wraps
import subprocess
import sys
import threading
import time
from urllib.parse import urlencode, urlsplit

from evaluator.validation import (TASKS, EXTENDED, suite, VERSION, SCHEMA, ZIP_LIMIT, DECODED_LIMIT, TASK_MOVES,
                                  TOTAL_MOVES, Invalid, iter_submission, parse)

ROOT = Path(__file__).resolve().parent
HF = "https://huggingface.co/oauth/"
DAY = 86400
TIMEOUT = 900
SECRET_KEYS = ("CAMBENCH_SECRET", "SPACE_SIGNING_SECRET")


def _worker(directory):
    if sys.platform == "linux":
        import resource
        memory = 6 * 1024**3
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_CPU, (TIMEOUT-5, TIMEOUT))
    from evaluator.replay import evaluate
    try:
        stream = iter_submission(sys.stdin.buffer.read(ZIP_LIMIT + 1))
        tasks = suite(next(stream))
        results = {tid: {"score": 0, "status": "missing"} for tid in tasks}
        for tid, (tools, moves) in stream:
            row = evaluate(tid, tools, moves, directory)
            del tools, moves
            if not (row["status"] in ("ok", "rejected") and 0 <= row["score"] <= 100):
                raise ValueError("Invalid simulator result")
            if row["status"] == "rejected":
                row["score"] = 0
            results[tid] = row
    except Invalid as exc:
        return {"status": "invalid", "error": str(exc)}
    return {"status": "done", "tasks": results, "score": round(
        math.fsum(r["score"] for r in results.values()) / len(tasks), 4
    )}


def run_replay(blob, refs):
    # Keep account credentials, session keys and the web process out of the scoring interpreter.
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LOCALAPPDATA", "USERPROFILE", "HOME")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.update(OPENBLAS_NUM_THREADS="1", NUMBA_NUM_THREADS="1", OMP_NUM_THREADS="1",
               NUMBA_CACHE_DIR=os.environ.get("NUMBA_CACHE_DIR", str(ROOT / ".runtime" / "jit")))
    job = subprocess.run([sys.executable, "-E", "-s", str(ROOT / "server.py"), "--worker", str(refs)],
                         cwd=ROOT, input=blob, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         timeout=TIMEOUT, check=True)
    if len(job.stdout) > 1_000_000:
        raise ValueError("Oversized result")
    return json.loads(job.stdout)


class StorageError(RuntimeError):
    """Durability is unavailable. Stop serving writes and rankings."""


class Snapshots:
    """Only immutable, closed database copies cross the private bucket boundary."""
    pattern = re.compile(r"runs-(\d{20})-([0-9a-f]{64})\.sqlite3")

    def __init__(self, location, database):
        self.folder = Path(location).resolve()
        self.database = database
        self.serial = 0
        if not self.folder.is_dir() or database.is_relative_to(self.folder):
            raise StorageError("Mount a private snapshot directory separately from local SQLite.")
        self.restore()

    def files(self):
        return sorted((p for p in self.folder.iterdir() if self.pattern.fullmatch(p.name)), reverse=True)

    @staticmethod
    def checksum(file):
        digest = sha256()
        with file.open("rb") as stream:
            while block := stream.read(1024 ** 2):
                digest.update(block)
        return digest.hexdigest()

    def restore(self):
        files = self.files()
        if not files:
            if any(self.folder.iterdir()) or self.database.exists():
                raise StorageError("Expected a snapshot or fresh empty storage.")
            return
        self.serial = int(self.pattern.fullmatch(files[0].name)[1])
        for file in files:
            with tempfile.TemporaryDirectory(dir=self.database.parent) as tmp:
                copy = Path(tmp) / "restore.sqlite3"
                shutil.copyfile(file, copy)
                if self.checksum(copy) != self.pattern.fullmatch(file.name)[2]:
                    continue
                try:
                    with closing(sqlite3.connect(copy)) as restored:
                        if restored.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                            continue
                        restored.execute("SELECT id, owner, revision, status, score FROM jobs LIMIT 0")
                        with closing(sqlite3.connect(self.database)) as target:
                            restored.backup(target)
                    return
                except sqlite3.DatabaseError:
                    continue
        raise StorageError("No valid CAMBench snapshot found.")

    def save(self):
        with tempfile.TemporaryDirectory(dir=self.database.parent) as tmp:
            copy = Path(tmp) / "snapshot.sqlite3"
            with closing(sqlite3.connect(self.database)) as src, closing(sqlite3.connect(copy)) as dst:
                src.backup(dst)
            digest = self.checksum(copy)
            self.serial = max(time.time_ns(), self.serial + 1)
            dest = self.folder / f"runs-{self.serial:020d}-{digest}.sqlite3"
            with copy.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out, 1024 ** 2)
            if self.checksum(dest) != digest:
                raise StorageError("Snapshot verification failed.")
            for old in self.files()[4:]:
                old.unlink()


def synchronized(method):
    """Do not expose a new score until its snapshot has been verified."""
    @wraps(method)
    def locked(self, *args, **kwargs):
        with self.lock:
            if self.failed:
                raise StorageError("Snapshot unavailable.")
            return method(self, *args, **kwargs)
    return locked


class Store:
    def __init__(self, directory, revision, snapshots=None):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "runs.sqlite3"
        self.revision = revision
        self.lock = threading.Lock()
        self.failed = False
        self.snapshots = Snapshots(snapshots, self.path) if snapshots else None
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, owner TEXT, created INTEGER, revision TEXT,
                ranked INTEGER, agent TEXT, backend TEXT, assisted INTEGER,
                status TEXT, score REAL, report TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS quota ON jobs(owner,created)")
            db.execute("CREATE INDEX IF NOT EXISTS board ON jobs(revision,ranked,status,score)")
            db.execute("UPDATE jobs SET status='interrupted' WHERE status IN ('queued','running')")

        self.persist()

    def persist(self):
        if self.snapshots:
            try:
                self.snapshots.save()
            except Exception as exc:
                self.failed = True
                raise StorageError("Snapshot unavailable.") from exc

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @synchronized
    def admit(self, owner, ranked, meta, job_id):
        now = int(time.time())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM jobs WHERE created < ? AND (ranked=0 OR status!='done')", (now-30*DAY,))
            db.execute("UPDATE jobs SET report=NULL WHERE created < ? AND report IS NOT NULL", (now-30*DAY,))
            if ranked:
                count = db.execute("""SELECT count(*) FROM jobs WHERE owner=? AND created>=? AND ranked=1
                    AND status NOT IN ('interrupted','error')""", (owner, now-now % DAY)).fetchone()[0]
                if count >= 3:
                    return False
            db.execute("""INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,'queued',NULL,NULL)""",
                       (job_id, owner, now, self.revision + (":50" if suite(meta) is EXTENDED else ""),
                        ranked, meta["agent"], meta["backend"], meta["human_in_loop"]))
        self.persist()
        return True

    @synchronized
    def update(self, job_id, result):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE jobs SET status=?,score=?,report=? WHERE id=?",
                       (result["status"], result.get("score"), json.dumps(result, allow_nan=False), job_id))

        if result["status"] != "running":
            self.persist()

    @synchronized
    def report(self, job_id, owner):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (job_id, owner)).fetchone()
        if row:
            data = json.loads(row["report"]) if row["report"] else {"status": row["status"], "score": row["score"]}
            return {**data, "id": job_id, "revision": row["revision"], "ranked": bool(row["ranked"]),
                    "human_in_loop": bool(row["assisted"])}

    @synchronized
    def leaders(self, extended=False, assisted=None):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT agent,backend,assisted AS human_in_loop,score,created FROM (
              SELECT *,row_number() OVER(PARTITION BY owner,assisted ORDER BY score DESC,created,id) AS pos
              FROM jobs WHERE revision=? AND (? IS NULL OR assisted=?) AND ranked=1 AND status='done'
            ) WHERE pos=1 ORDER BY score DESC,created LIMIT 100""",
                              (self.revision + (":50" if extended else ""), assisted, assisted))
            return [{**dict(r), "human_in_loop": bool(r["human_in_loop"])} for r in rows]


def _exchange(client, secret, callback, code, verifier):
    import requests
    token = requests.post(HF+"token", timeout=12, allow_redirects=False,
                          auth=(client, secret) if secret else None,
                          data={"client_id": client, "grant_type": "authorization_code", "code": code,
                                "redirect_uri": callback, "code_verifier": verifier})
    token.raise_for_status()
    value = token.json()["access_token"]
    identity = requests.get(HF+"userinfo", timeout=12, allow_redirects=False,
                            headers={"Authorization": "Bearer "+value})
    identity.raise_for_status()
    return identity.json()["sub"]


def load_references(directory: Path):
    """Resolve the trusted mounted directory or load a pinned private Hugging Face revision."""
    dataset = os.getenv("CAMBENCH_REF_DATASET")
    if not dataset:
        return directory
    import requests
    revision = os.getenv("CAMBENCH_REF_REVISION", "")
    token = os.getenv("HF_TOKEN")
    if not (re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", dataset)
            and re.fullmatch("[0-9a-f]{40}", revision) and token):
        raise RuntimeError("Set a reference dataset, a full commit SHA, and a scoped HF_TOKEN.")
    pinned = directory / revision
    pinned.mkdir(parents=True, exist_ok=True, mode=0o700)
    for tid in EXTENDED if os.getenv("CAMBENCH_EXTENDED") == "1" else TASKS:
        dest = pinned / (tid + ".npz")
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{revision}/{tid}.npz"
        with requests.get(url, headers={"Authorization": "Bearer " + token}, stream=True, timeout=60) as res:
            if res.status_code != 200:
                raise RuntimeError(f"Reference {tid} failed to load (HTTP {res.status_code}).")
            with tempfile.NamedTemporaryFile(dir=pinned, delete=False) as temp:
                for chunk in res.iter_content(1024 * 1024):
                    if temp.tell() + len(chunk) > 96 * 1024**2:
                        raise ValueError("Reference file too large.")
                    temp.write(chunk)
            Path(temp.name).replace(dest)
    return pinned


def create_app(*, runner=run_replay):
    from flask import Flask, request, session, redirect, send_from_directory
    app = Flask(__name__, static_folder=None)
    mode = os.getenv("CAMBENCH_MODE", "local")
    ranked = mode == "ranked"
    if mode not in ("ranked", "local"):
        raise RuntimeError("Bad CAMBENCH_MODE")
    refs = Path(os.getenv("CAMBENCH_REFERENCES", ROOT / "references")).resolve()
    db_path = Path(os.getenv("CAMBENCH_DATA", ROOT / ".runtime")).resolve()
    origin = os.getenv("CAMBENCH_ORIGIN", "").rstrip("/")
    client = os.getenv("OAUTH_CLIENT_ID", "")
    key = next((os.environ[k] for k in SECRET_KEYS if os.getenv(k)), "")
    if ranked and not (client and len(key) >= 32 and os.getenv("CAMBENCH_DATA")
                       and re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", origin)):
        raise RuntimeError("Ranked mode requires OAuth client, signing key, HTTPS origin and persistent CAMBENCH_DATA.")
    if not ranked and os.getenv("SPACE_ID"):
        raise RuntimeError("Local mode is loopback only. Configure ranked mode before hosting on Spaces.")
    app.config.update(SECRET_KEY=key or secrets.token_hex(32), MAX_CONTENT_LENGTH=ZIP_LIMIT,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=ranked, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_NAME="__Host-cambench" if ranked else "cambench",
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=4),
                      TRUSTED_HOSTS=[urlsplit(origin).hostname] if ranked else ["127.0.0.1", "localhost", "::1"])
    refs = load_references(refs)
    if (refs / "v03").is_dir():
        refs = refs / "v03"
    callback = origin + "/login/callback"
    available = [tid for tid in EXTENDED if (refs / (tid + ".npz")).is_file()]
    if ranked and runner is run_replay:
        if not set(TASKS).issubset(available):
            raise RuntimeError("All ten reference files are required in ranked mode.")
        from evaluator.replay import _reference
        for tid in available:
            _reference(tid, refs)
    # Separate boards whenever reference data or replay code changes.
    fingerprint = sha256(VERSION.encode())
    for file in [*(refs / (tid + ".npz") for tid in available), *sorted((ROOT/"evaluator").glob("*.py"))]:
        fingerprint.update(file.name.encode())
        with file.open("rb") as fd:
            fingerprint.update(sha256(fd.read()).digest())
    revision = fingerprint.hexdigest()[:16]
    staging = os.getenv("CAMBENCH_STAGING") == "1"
    snapshot_dir = os.getenv("CAMBENCH_SNAPSHOT_DIR")
    store = Store(db_path, revision, snapshot_dir)
    slots = threading.BoundedSemaphore(5)
    jobs = queue.Queue(maxsize=5)
    lock = threading.Lock()
    worker = None

    def process():
        nonlocal worker
        while True:
            try:
                job_id, blob = jobs.get(timeout=30)
            except queue.Empty:
                with lock:
                    if jobs.empty():
                        worker = None
                        return
                continue
            try:
                store.update(job_id, {"status": "running"})
                result = runner(blob, refs)
                store.update(job_id, result)
            except StorageError:
                app.logger.error("Snapshot storage unavailable. Restore storage and restart.")
            except Exception as exc:
                app.logger.error("Replay worker failed: %s", type(exc).__name__)
                try:
                    store.update(job_id, {"status": "error", "error": "Replay failed. This run is not ranked."})
                except StorageError:
                    app.logger.error("Snapshot storage unavailable.")
            finally:
                del blob
                jobs.task_done()
                slots.release()

    def identity():
        return session.get("owner") if ranked else "local"

    @app.after_request
    def protect(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'self' https://huggingface.co")
        if request.path.startswith(("/api/", "/login")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/login")
    def login():
        if not ranked:
            return redirect("/")
        session.clear()
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        session.update(state=state, verifier=verifier, started=int(time.time()))
        challenge = base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return redirect(HF+"authorize?"+urlencode(dict(client_id=client, response_type="code",
                            redirect_uri=callback, scope="openid profile", state=state,
                            code_challenge=challenge, code_challenge_method="S256")))

    @app.get("/login/callback")
    def callback_view():
        expected = session.pop("state", "")
        verifier = session.pop("verifier", "")
        started = session.pop("started", 0)
        code = request.args.get("code")
        supplied = request.args.get("state", "")
        if not (ranked and expected and verifier and supplied.isascii() and hmac.compare_digest(supplied, expected)
                and code and 0 <= time.time()-started <= 600):
            return {"error": "Invalid or expired sign-in."}, 400
        try:
            subject = _exchange(client, os.getenv("OAUTH_CLIENT_SECRET"), callback, code, verifier)
            if not isinstance(subject, str) or not subject:
                raise ValueError("Missing identity")
        except Exception:
            return {"error": "Hugging Face login failed. Please retry."}, 403
        session.clear()
        session.permanent = True
        session["owner"] = hmac.new(key.encode(), b"owner:"+subject.encode(), sha256).hexdigest()
        session["csrf"] = secrets.token_urlsafe(32)
        return redirect("/#runs")

    @app.before_request
    def check_origin():
        if request.method != "POST":
            return
        if ranked:
            if not identity():
                return {"error": "Please sign in."}, 401
            if request.headers.get("Origin") != origin or not session.get("csrf") or request.headers.get("X-CSRF") != session["csrf"]:
                return {"error": "Refresh this page before submitting."}, 403
        elif "Origin" in request.headers and request.headers["Origin"] != request.host_url.rstrip("/"):
            return {"error": "Wrong origin."}, 403

    @app.post("/api/logout")
    def logout():
        session.clear()
        return {"ok": True}

    @app.errorhandler(StorageError)
    def storage_error(_):
        return {"error": "Ranking storage unavailable."}, 503

    @app.get("/api/status")
    def status():
        return {"version": VERSION, "schema": SCHEMA,
                "limits": {"task_moves": TASK_MOVES, "total_moves": TOTAL_MOVES,
                           "zip_bytes": 24 * 1024**2, "expanded_bytes": 96 * 1024**2,
                           "extended_moves": len(EXTENDED) * TASK_MOVES,
                           "extended_zip_bytes": ZIP_LIMIT, "extended_expanded_bytes": DECODED_LIMIT},
                "mode": mode, "revision": revision, "ready_tasks": available,
                "extended_ready": len(available) == len(EXTENDED) and not store.failed,
                "staging": staging, "ready": not store.failed and set(TASKS).issubset(available) and (ROOT/"evaluator/replay.py").is_file(),
                "authenticated": bool(identity()), "csrf": session.get("csrf") if ranked else None,
                "waiting": jobs.qsize(), "origin": origin if ranked else ""}

    @app.get("/api/leaderboard")
    def leaderboard():
        selected = request.args.get("suite", "core")
        track = request.args.get("track", "all")
        if selected not in ("core", "extended") or track not in ("all", "autonomous", "assisted"):
            return {"error": "Invalid leaderboard selection."}, 400
        assisted = None if track == "all" else track == "assisted"
        extended = selected == "extended"
        return {"mode": mode, "suite": selected, "track": track,
                "revision": revision + (":50" if extended else ""),
                "entries": store.leaders(extended, assisted) if ranked else []}

    @app.get("/api/jobs/<job_id>")
    def fetch_job(job_id):
        data = store.report(job_id, identity()) if identity() else None
        return data or ({"error": "No matching submission."}, 404)

    @app.errorhandler(413)
    def too_large(_):
        return {"error": "Archive exceeds 80 MiB."}, 413

    @app.post("/api/submit")
    def submit():
        nonlocal worker
        if request.mimetype != "application/zip":
            return {"error": "Expected application/zip."}, 415
        if ranked and request.headers.get("X-CAMBench-Consent") != "publish":
            return {"error": "Consent required for ranked submissions."}, 400
        if not slots.acquire(blocking=False):
            return {"error": "Queue full. Try later."}, 429
        accepted = False
        try:
            blob = request.get_data(cache=False)
            meta, included = parse(blob, header_only=True)
            if not set(included).issubset(available) or (ranked and not set(suite(meta)).issubset(available)):
                return {"error": "Reference data unavailable for this run."}, 503
            job_id = secrets.token_hex(24)
            if not store.admit(identity(), ranked, meta, job_id):
                return {"error": "Three submissions per account per UTC day."}, 429
            with lock:
                jobs.put_nowait((job_id, blob))
                accepted = True
                if not worker or not worker.is_alive():
                    worker = threading.Thread(target=process, daemon=True)
                    worker.start()
            return {"id": job_id, "status": "queued"}, 202
        except Invalid as exc:
            return {"error": str(exc)}, 400
        finally:
            if not accepted:
                slots.release()

    @app.get("/docs/SUBMISSION.md")
    def submission_docs():
        return send_from_directory(ROOT/"docs", "SUBMISSION.md", mimetype="text/plain")

    @app.get("/")
    def front():
        return send_from_directory(ROOT/"space", "index.html")

    @app.get("/<path:name>")
    def static_file(name):
        return send_from_directory(ROOT/"space", name)

    return app


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        result = _worker(Path(sys.argv[2]))
        print(json.dumps(result, allow_nan=False))
    else:
        from waitress import serve
        serve(create_app(), host="0.0.0.0" if os.getenv("CAMBENCH_MODE") == "ranked" else os.getenv("CAMBENCH_BIND", "127.0.0.1"),
              port=int(os.getenv("PORT", "7860")), threads=4, max_request_body_size=ZIP_LIMIT+1,
              channel_timeout=60, connection_limit=48, expose_tracebacks=False)
