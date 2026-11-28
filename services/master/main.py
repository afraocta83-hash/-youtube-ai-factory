import json
import os
import re
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel, HttpUrl

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env.local")
DB_PATH = Path(os.getenv("CLIPPER_DB_PATH", str(ROOT / "data" / "clipper.sqlite3")))
ARTIFACT_DIR = Path(os.getenv("CLIPPER_ARTIFACT_DIR", str(ROOT / "artifacts")))
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
MASTER_TOKEN = os.getenv("CLIPPER_API_TOKEN", "")
WORKER_TOKEN = os.getenv("CLIPPER_WORKER_TOKEN", "")
MAX_ARTIFACT_BYTES = int(os.getenv("CLIPPER_MAX_ARTIFACT_BYTES", str(500 * 1024 * 1024)))
AGENT_NAMES = ["Source Agent", "Transcription Agent", "Highlight Agent", "Editing Agent", "Subtitle Agent", "Thumbnail Agent", "QC Agent"]

app = FastAPI(title="Lerry Clipper Local Master", version="1.0.0")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect():
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, source_url TEXT NOT NULL, status TEXT NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL,
        rights_confirmed INTEGER NOT NULL, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, error TEXT, result_json TEXT,
        agent_state_json TEXT
    )""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
    if "agent_state_json" not in columns:
        db.execute("ALTER TABLE jobs ADD COLUMN agent_state_json TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS worker_state (
        id INTEGER PRIMARY KEY CHECK (id=1), last_seen TEXT NOT NULL,
        current_job TEXT, agents_json TEXT NOT NULL
    )""")
    return db


def authorize(value: Optional[str], expected: str):
    if not expected:
        raise HTTPException(status_code=503, detail="Local machine token belum dibuat. Jalankan services/local/start-all.bat.")
    if value != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Unauthorized")


def parse_json(value, fallback):
    try:
        return json.loads(value) if value else fallback
    except (TypeError, ValueError):
        return fallback


def default_agents(status="idle"):
    return {name: {"status": status, "progress": 0, "message": "Menunggu tugas"} for name in AGENT_NAMES}


def public_job(row):
    result = parse_json(row["result_json"], {})
    agents = parse_json(row["agent_state_json"], default_agents())
    return {
        "id": row["id"], "status": row["status"], "progress": row["progress"],
        "message": row["message"], "error": row["error"],
        "clips": result.get("clips", []), "qc_report": result.get("qc_report"),
        "metadata": result.get("metadata"), "agents": agents,
        "created_at": row["created_at"], "updated_at": row["updated_at"]
    }


class CreateJob(BaseModel):
    source_url: HttpUrl
    rights_confirmed: bool


class WorkerUpdate(BaseModel):
    status: str
    progress: int = 0
    message: str
    error: Optional[str] = None
    result_json: Optional[str] = None
    agents: Optional[dict] = None


class Heartbeat(BaseModel):
    current_job: Optional[str] = None
    agents: dict


@app.on_event("startup")
def startup():
    db = connect()
    db.close()


@app.get("/health")
def health():
    return {"ok": True, "service": "lerry-clipper-local-master", "mode": "local-windows"}


@app.get("/stats")
def get_stats(authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    db = connect()
    try:
        rows = db.execute("SELECT status, created_at, result_json FROM jobs").fetchall()
        counts = {"queued": 0, "processing": 0, "review": 0, "completed": 0, "failed": 0}
        weekly = [0, 0, 0, 0, 0, 0, 0]
        clips_completed = 0
        for row in rows:
            status = row["status"]
            if status in counts:
                counts[status] += 1
            try:
                created = datetime.fromisoformat(row["created_at"])
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                age_days = (datetime.now(timezone.utc).date() - created.astimezone(timezone.utc).date()).days
                if 0 <= age_days < 7:
                    weekly[created.weekday()] += 1
            except (TypeError, ValueError):
                pass
            result = parse_json(row["result_json"], {})
            clips_completed += len(result.get("clips", []))
        total = len(rows)
        finished = counts["completed"]
        success_rate = round((finished / total) * 100, 2) if total else 0
        return {
            "ok": True,
            "jobs_total": total,
            "jobs_queued": counts["queued"],
            "jobs_processing": counts["processing"] + counts["review"],
            "jobs_completed": finished,
            "jobs_failed": counts["failed"],
            "clips_completed": clips_completed,
            "clips_uploaded": 0,
            "weekly_jobs": weekly,
            "success_rate": success_rate,
            "updated_at": now(),
            "youtube_connected": False
        }
    finally:
        db.close()


@app.get("/agents")
def get_agents(authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    db = connect()
    try:
        row = db.execute("SELECT * FROM worker_state WHERE id=1").fetchone()
        if row is None:
            return {"ok": True, "online": False, "last_seen": None, "current_job": None, "agents": default_agents("offline")}
        seen = datetime.fromisoformat(row["last_seen"])
        online = (datetime.now(timezone.utc) - seen).total_seconds() <= 30
        agents = parse_json(row["agents_json"], default_agents("offline"))
        if not online:
            agents = {name: {**data, "status": "offline"} for name, data in agents.items()}
        return {"ok": True, "online": online, "last_seen": row["last_seen"], "current_job": row["current_job"], "agents": agents}
    finally:
        db.close()


@app.post("/jobs", status_code=202)
def create_job(payload: CreateJob, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    host = payload.source_url.host.lower().rstrip(".")
    allowed = host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
    if payload.source_url.scheme != "https" or not allowed:
        raise HTTPException(status_code=400, detail="Hanya URL YouTube HTTPS yang didukung pada versi ini.")
    if not payload.rights_confirmed:
        raise HTTPException(status_code=400, detail="Konfirmasi hak penggunaan wajib.")
    job_id, stamp = str(uuid.uuid4()), now()
    db = connect()
    try:
        active = db.execute("SELECT COUNT(*) AS n FROM jobs WHERE status IN ('queued','processing')").fetchone()["n"]
        if active >= int(os.getenv("CLIPPER_MAX_QUEUED_JOBS", "3")):
            raise HTTPException(status_code=429, detail="Antrean penuh. Selesaikan pekerjaan aktif sebelum menambah job.")
        db.execute(
            "INSERT INTO jobs (id,source_url,status,progress,message,rights_confirmed,created_at,updated_at,agent_state_json) VALUES (?,?,?,?,?,?,?,?,?)",
            (job_id, str(payload.source_url), "queued", 0, "Link diterima. Menunggu Worker lokal.", 1, stamp, stamp, json.dumps(default_agents()))
        )
        db.commit()
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return {"ok": True, "job": public_job(row)}
    finally:
        db.close()


@app.get("/jobs/{job_id}")
def get_job(job_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    db = connect()
    try:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
        return {"ok": True, "job": public_job(row)}
    finally:
        db.close()


@app.post("/worker/heartbeat")
def worker_heartbeat(payload: Heartbeat, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, WORKER_TOKEN)
    db = connect()
    try:
        stamp = now()
        previous = db.execute("SELECT last_seen,current_job FROM worker_state WHERE id=1").fetchone()
        if previous and previous["current_job"] and payload.current_job is None:
            db.execute(
                "UPDATE jobs SET status='queued',progress=0,message='Worker restart terdeteksi; job dikembalikan ke antrean.',error=NULL,updated_at=? WHERE id=? AND status='processing'",
                (stamp, previous["current_job"])
            )
        db.execute(
            "INSERT INTO worker_state (id,last_seen,current_job,agents_json) VALUES (1,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,current_job=excluded.current_job,agents_json=excluded.agents_json",
            (stamp, payload.current_job, json.dumps(payload.agents))
        )
        db.commit()
        return {"ok": True}
    finally:
        db.close()


@app.post("/worker/jobs/claim")
def claim_job(authorization: Optional[str] = Header(default=None)):
    authorize(authorization, WORKER_TOKEN)
    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
        if row is None:
            db.commit()
            return {"job": None}
        stamp = now()
        db.execute("UPDATE jobs SET status='processing',progress=1,message=?,updated_at=? WHERE id=?",
                   ("Worker lokal mengambil job. Source Agent mulai bekerja.", stamp, row["id"]))
        db.commit()
        updated = db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
        return {"job": {**public_job(updated), "source_url": updated["source_url"]}}
    finally:
        db.close()


@app.post("/worker/jobs/{job_id}/status")
def update_job(job_id: str, payload: WorkerUpdate, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, WORKER_TOKEN)
    allowed = {"processing", "review", "completed", "failed"}
    if payload.status not in allowed or not 0 <= payload.progress <= 100:
        raise HTTPException(status_code=400, detail="Status atau progress worker tidak valid.")
    db = connect()
    try:
        cur = db.execute(
            "UPDATE jobs SET status=?,progress=?,message=?,error=?,result_json=COALESCE(?,result_json),agent_state_json=COALESCE(?,agent_state_json),updated_at=? WHERE id=?",
            (payload.status, payload.progress, payload.message, payload.error, payload.result_json,
             json.dumps(payload.agents) if payload.agents is not None else None, now(), job_id)
        )
        db.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
        return {"ok": True}
    finally:
        db.close()


@app.post("/worker/jobs/{job_id}/artifacts")
async def upload_artifact(job_id: str, file: UploadFile = File(...), authorization: Optional[str] = Header(default=None)):
    authorize(authorization, WORKER_TOKEN)
    safe_name = Path(file.filename or "artifact.bin").name
    if not safe_name or len(safe_name) > 180 or not re.fullmatch(r"[A-Za-z0-9._-]+", safe_name):
        raise HTTPException(status_code=400, detail="Nama file artifact tidak valid.")
    if Path(safe_name).suffix.lower() not in {".mp4", ".jpg", ".jpeg", ".png", ".json", ".srt", ".txt"}:
        raise HTTPException(status_code=400, detail="Jenis artifact tidak diizinkan.")
    db = connect()
    try:
        if db.execute("SELECT id FROM jobs WHERE id=?", (job_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    finally:
        db.close()
    target_dir = ARTIFACT_DIR / job_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / safe_name
    size = 0
    try:
        with target.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_ARTIFACT_BYTES:
                    output.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="Artifact melewati batas ukuran lokal.")
                output.write(chunk)
    finally:
        await file.close()
    return {"ok": True, "name": safe_name, "size": size, "url": f"/artifacts/{job_id}/{safe_name}"}


@app.get("/artifacts/{job_id}/{filename}")
def get_artifact(job_id: str, filename: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    if not re.fullmatch(r"[a-f0-9-]{36}", job_id, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="ID job tidak valid.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,180}", filename):
        raise HTTPException(status_code=400, detail="Nama file tidak valid.")
    target = (ARTIFACT_DIR / job_id / filename).resolve()
    if ARTIFACT_DIR.resolve() not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact tidak ditemukan.")
    return FileResponse(target, filename=filename)


@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization, MASTER_TOKEN)
    db = connect()
    try:
        cur = db.execute(
            "UPDATE jobs SET status='queued',progress=0,message='Job dimasukkan kembali ke antrean.',error=NULL,result_json=NULL,agent_state_json=?,updated_at=? WHERE id=? AND status='failed'",
            (json.dumps(default_agents()), now(), job_id)
        )
        db.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="Job tidak ditemukan atau belum berstatus gagal.")
        return {"ok": True, "job_id": job_id, "status": "queued"}
    finally:
        db.close()
