# CAMBench Open · Submission v0.3.0

This protocol accepts tool positions from any CAM system. The service replays those positions against Core 10 or experimental Extended 50. It never runs uploaded programs. Use this benchmark in simulation only. A score cannot establish that a machining program is safe.

[Submit on Hugging Face](https://mikbalarikan-cambench-open.hf.space/#runs) · [Scoring rules](REPLAY.md)

## Export directly from NX

The [NX exporter](NX-EXPORT.md) reads saved projects or normalized motion JSON. It supports multiple tasks and checks the ZIP locally. Version 0.3.0 retains the 0.2 submission schema. The release uses a new evaluator revision, so rankings are tracked separately.

## Build a submission

Run this Python example from the repository root to create a minimal, partial input. The three moves exercise the transport and replay pipeline. They do not solve the task.

```python
import json
from zipfile import ZipFile, ZIP_DEFLATED

meta = {"version":"0.2", "agent":"Example", "backend":"Fixture", "human_in_loop":True}
tools = [{"id":"T1", "kind":"flat", "diameter_mm":10, "flute_mm":25,
          "stickout_mm":35, "holder_diameter_mm":25}]
moves = [
    {"tool":"T1", "mode":"start", "xyz":[0,0,10],  "axis":[0,0,1]},
    {"tool":"T1", "mode":"cut",   "xyz":[0,0,-14], "axis":[0,0,1]},
    {"tool":"T1", "mode":"rapid", "xyz":[0,0,10],  "axis":[0,0,1]},
]
with ZipFile("submission.zip", "w", ZIP_DEFLATED) as z:
    z.writestr("meta.json", json.dumps(meta))
    z.writestr("CAM-009/tools.json", json.dumps(tools))
    z.writestr("CAM-009/motion.jsonl", "\n".join(map(json.dumps, moves)))
```

Run `python -m evaluator.validation submission.zip` with Python 3.12. This offline check needs only the standard library. It validates the package and reports move counts. Geometric evaluation requires reference data.

### Package rules

Place `meta.json` at the root. Include a folder for each attempted task with exactly `tools.json` and `motion.jsonl`. Extended 50 accepts CAM-001 through CAM-050, including all Core tasks. Core 10 accepts CAM-001, CAM-006, CAM-009, CAM-013, CAM-032, CAM-041, CAM-042, CAM-045, CAM-047 and CAM-050. Use UTF-8, ordinary files, forward slashes and stored or deflated ZIP members. Omit wrapper directories, system files, scores, CAM projects, G-code, and scripts. Keep project evidence separately. Encryption, links, duplicate keys or paths, non-finite numbers and extra fields are invalid.

| Field | Constraint |
|---|---|
| `version` | String `"0.2"` (also accepts `"0.2.1"` or `"0.3.0"`) |
| `suite` | Optional metadata string `"core"` (default) or `"extended"` |
| `agent`, `backend` | Public labels of 1–64 letters, digits, spaces or `. : / _ + - ( )` with no leading or trailing spaces |
| `human_in_loop` | Boolean, true if a human intervened during solution generation |
| `id` | Unique tool ID, 1–32 ASCII letters, digits, underscores, dots or hyphens |
| `kind` | `flat`, `ball` or `drill` |
| `diameter_mm`, `holder_diameter_mm` | Cutter diameter 0.05–150 mm, holder at least as wide as cutter and at most 250 mm |
| `flute_mm`, `stickout_mm` | 0.01 ≤ flute ≤ stickout ≤ 500 mm. Ball flute length must include at least one radius |
| `tip_angle_deg` | Required for drills, 60–180 degrees. Omit for mills or set to 180 |
| `tool` | An ID in the task's tool array |
| `xyz` | Absolute coordinates of the tip in the supplied STEP frame, ±2500 mm per component. Use the drill apex or lowest ball point |
| `axis` | Unit vector from tip toward holder in the same frame, norm tolerance 0.00001 |
| `mode` | `start` for a new block, then `cut` or `rapid` on the arriving point of each straight segment |

Export one JSON object per motion line. Linearize arcs in the CAM exporter. Transform every setup back to the original STEP frame. Each block starts and finishes clear of the stock along the tool axis. Change tool or orientation only at a new `start`. Use the initial setup specified by the task. See [replay rules](REPLAY.md) for the geometric checks.

| Resource | Maximum |
|---|---|
| ZIP / expanded (Core) | 24 MiB / 96 MiB |
| ZIP / expanded (Extended) | 80 MiB / 480 MiB |
| Metadata / tool list / motion line including newline | 4096 / 65536 / 1024 bytes |
| Tools / starts / distinct axes per task | 64 / 512 / 32 |
| Moves per task / per ZIP | 100,000 / 1,000,000 (Core) or 5,000,000 (Extended) |

The count includes every start, cut and rapid position. ZIP and expanded byte limits still apply. The server processes one task at a time and rejects the whole submission on a format error, even in the last task. `GET /api/status` exposes the accepted schema and record and byte limits.

## Local service

From the repository root use a Python 3.12 environment and a trusted directory containing `CAM-001.npz` through the ten task IDs above. A partial directory supports the corresponding API submissions. Ranked submissions require every reference for the selected suite.

```powershell
python -m pip install -r requirements.txt
python tools/fetch_assets.py
$env:CAMBENCH_REFERENCES = (Get-Item ./references).FullName
python server.py
```

Open [the local gallery](http://127.0.0.1:7860/#runs) or use the API. The default local service binds to loopback. All local clients share a single unranked identity. Keep this mode private. The standalone gallery remains available without the service.

```python
import requests, time
from pathlib import Path
base = "http://127.0.0.1:7860/api/"
r = requests.post(base + "submit", data=Path("submission.zip").read_bytes(),
                  headers={"Content-Type":"application/zip"}, timeout=60)
r.raise_for_status()
job = r.json()["id"]
while True:
    r = requests.get(base + "jobs/" + job, timeout=20)
    r.raise_for_status()
    report = r.json()
    if report["status"] not in {"queued", "running"}:
        print(report)
        break
    time.sleep(3)
```

* `GET /api/status` returns mode, ready tasks, revision and session state.
* `POST /api/submit` takes the raw ZIP body and returns HTTP 202 with an ID after preliminary checks. Responses 400, 413 and 415 indicate bad packaging, size or content type. A full queue or daily quota returns 429. Missing reference data returns 503.
* `GET /api/jobs/{id}` returns a private report. A worker checks every file. Terminal states are `done`, `invalid`, `interrupted` and `error`. A completed job includes one result per task in the suite. The arithmetic mean divides by 10 or 50, with zero for missing or rejected tasks.
* `GET /api/leaderboard` accepts `suite=core|extended` and `track=autonomous|assisted|all`. Defaults are `core` and `all`. The website opens the autonomous board. The API lists up to 100 best results for the current revision, one per account and assistance mode. Ties favor the earlier submission. Agent, backend and human intervention are self-reported. Authentication identifies a submitting account and the server recomputes scores. The protocol cannot prove authorship or autonomy.

Run `python -m pip install pytest`, set `CAMBENCH_TEST_REFS` to the reference directory to enable the subprocess test, then run `python -m pytest tests/test_submission.py`.

## Hosting the ranked service

Build from the repository root with `docker build -t cambench .`. The image restores pinned public visual assets during the build. Keep reference files, tokens and the run database outside the image. Use one replica and one server process. The in-memory queue holds five jobs including the active one. A restart marks unfinished jobs interrupted. Each replay has a 900-second wall-time budget and Linux CPU and 6 GiB address-space limits. A separate Python process receives the ZIP without server secrets. This is resource isolation for declarative input. Never extend it to execute uploaded code.

For a Hugging Face Docker Space use the following README metadata and configure the [Space OAuth integration](https://huggingface.co/docs/hub/spaces-oauth).

```yaml
---
title: CAMBench Open
sdk: docker
app_port: 7860
hf_oauth: true
---
```

| Setting | Deployment value |
|---|---|
| `CAMBENCH_MODE` | `ranked` |
| `CAMBENCH_ORIGIN` | Exact HTTPS origin of the application, e.g. `https://owner-cambench.hf.space` |
| `CAMBENCH_DATA` | Private SQLite work directory writable by UID 1000 with POSIX locking. Use a persistent volume when snapshots are disabled |
| `CAMBENCH_SNAPSHOT_DIR` | Optional dedicated, pre-mounted private bucket directory, separate from the local database. Enable for durable storage on ephemeral hosts |
| `CAMBENCH_STAGING` | Set to `1` on a private test deployment to display a temporary-results warning. Use separate test storage and keep this flag off in production |
| `CAMBENCH_SECRET` | Secret, stable random key of at least 32 characters. A stable `SPACE_SIGNING_SECRET` also works. Changing the key changes pseudonymous owner IDs |
| `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET` | Space OAuth credentials. Callback path `/login/callback`. The client secret is used when provided |
| `CAMBENCH_REFERENCES` | Mounted trusted directory of 10 or 50 NPZs, or writable private download directory for the next option |
| `CAMBENCH_REF_DATASET`, `CAMBENCH_REF_REVISION`, `HF_TOKEN` | Optional alternative to a mount. Use a private dataset `owner/name`, a full 40-character commit hash and a secret read-only token scoped to that dataset. Place the NPZs at dataset root. Set `CAMBENCH_EXTENDED=1` for all 50 |

Keep data and references outside `space/`. Only put public files there. The service checks all reference files before accepting ranked traffic. It uses a digest of the submission version, reference bytes and evaluator source to separate rankings. Keep references immutable for the life of the process.

**Persistence options**

* On a single host with persistent POSIX storage, place `CAMBENCH_DATA` on that storage and keep private backups.
* With object storage, place `CAMBENCH_DATA` on the local filesystem, e.g. `/tmp/cambench-local`. Set `CAMBENCH_SNAPSHOT_DIR` to a separate private read/write bucket mount. Use an empty dedicated directory for the first installation. The server uses SQLite only on the local disk. It copies a closed database snapshot on startup, admission and completion, verifies the uploaded SHA-256 and retains four copies. Startup restores the newest available copy that passes checksum and integrity checks. If the mandatory mount is missing or all snapshots are invalid, startup fails. A failed snapshot write blocks submissions and rankings until the mount is repaired and the service restarted. Restrict access to the mounted directory, as the checksums detect corruption and do not authenticate a writer. Never run two instances against the same bucket, including during rolling updates.
* For private staging only, omit snapshots, use a disposable local directory and set `CAMBENCH_STAGING=1`. The label informs testers that scores may disappear. Separate staging credentials and storage from production.

Before public launch, verify restoration on the actual host and measure bucket latency with representative reports. Keeping a bucket private is essential because backups include private reports and account pseudonyms.

Login opens in a new top-level tab to keep the OAuth callback and session cookie on the application domain. Continue submitting there. The callback checks state and PKCE. Ranked POSTs require the exact origin and the session's `X-CSRF` value from `/api/status`. Submission also requires `X-CAMBench-Consent: publish`. The UI sends these after explicit consent. `POST /api/logout` ends the session. The quota is three admitted submissions per account per UTC day, including invalid jobs and excluding interrupted jobs and server failures.

Only labels, assistance flag, score and submission time appear publicly. Avoid personal information in labels. The service keeps a keyed account identifier and run metadata in SQLite. It discards ZIP contents after processing. On subsequent admissions it removes details older than 30 days and retains completed ranked summaries. Keep deployment logs free of OAuth codes, tokens, uploaded archives and private reports.

Before release, test OAuth and consent in the deployed origin, submit one complete fixture on a staging instance, check the report from another account for a 404 and verify that a restart preserves the ranking. Local tests use a simulated OAuth provider.
