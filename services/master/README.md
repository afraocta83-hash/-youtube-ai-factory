# Lerry Clipper Master — Local Windows

FastAPI Master owns the SQLite queue, job lifecycle, seven-agent telemetry, and local artifact serving.

## Run from repository root

```powershell
python -m pip install -r services/master/requirements.txt
cd services/master
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The Master loads the repository-root `.env.local` automatically. The recommended launcher is `services/local/start-all.bat`, which creates the local tokens and starts all services.

## Local configuration

- `CLIPPER_API_TOKEN`: dashboard-to-Master token.
- `CLIPPER_WORKER_TOKEN`: Worker-to-Master token.
- `CLIPPER_DB_PATH`: SQLite database path.
- `CLIPPER_ARTIFACT_DIR`: shared artifact directory used by both Master and Worker.
- `CLIPPER_MAX_QUEUED_JOBS`: maximum queued + processing jobs (default 3).
- `CLIPPER_MAX_ARTIFACT_BYTES`: artifact upload cap (default 500 MiB).

Master binds to loopback in the launcher. Do not expose it publicly without a separate security review.
