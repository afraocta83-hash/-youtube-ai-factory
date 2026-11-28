from pathlib import Path
import secrets
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env.local"
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
(DATA / "artifacts").mkdir(exist_ok=True)
(DATA / "work").mkdir(exist_ok=True)

existing = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""
values = {}
for line in existing.splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        continue
    key, value = stripped.split("=", 1)
    values[key.strip()] = value.strip()

# Force local-only endpoints and local storage paths. Preserve existing API keys and non-empty tokens.
defaults = {
    "CLIPPER_MASTER_URL": "http://127.0.0.1:8000",
    "CLIPPER_API_TOKEN": secrets.token_urlsafe(40),
    "CLIPPER_WORKER_TOKEN": secrets.token_urlsafe(40),
    "CLIPPER_DB_PATH": str(DATA / "clipper.sqlite3"),
    "CLIPPER_ARTIFACT_DIR": str(DATA / "artifacts"),
    "CLIPPER_WORK_DIR": str(DATA / "work"),
    "CLIPPER_WHISPER_MODEL": "tiny",
    "CLIPPER_MAX_CLIPS": "5",
    "CLIPPER_MAX_SOURCE_GB": "2",
    "CLIPPER_POLL_SECONDS": "5",
    "CLIPPER_MAX_QUEUED_JOBS": "3",
    "GROQ_API_KEY": "",
    "GROQ_API_KEY2": "",
    "GROQ_API_KEY3": "",
    "GROQ_MODEL": "openai/gpt-oss-120b",
    "QWEN_API_KEY": "",
    "QWEN_BASE_URL": "",
    "QWEN_MODEL": "qwen3.8-flash",
}
for key, default in defaults.items():
    if key in {"CLIPPER_MASTER_URL", "CLIPPER_DB_PATH", "CLIPPER_ARTIFACT_DIR", "CLIPPER_WORK_DIR"}:
        values[key] = default
    elif not values.get(key):
        values[key] = default

ordered = [
    "# Generated/updated by services/local/bootstrap.py. Keep private; .env.local is ignored by Git.",
    *[f"{key}={values[key]}" for key in defaults],
    *[f"{key}={value}" for key, value in values.items() if key not in defaults],
]
ENV_FILE.write_text("\n".join(ordered) + "\n", encoding="utf-8")
print("Konfigurasi lokal disiapkan. Token dan API key yang sudah ada tidak ditampilkan atau ditimpa.")
print(f"Project: {ROOT}")
print(f"Python: {sys.version.split()[0]}")
missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
if missing:
    print("PERLU INSTALASI: " + ", ".join(missing) + " belum ditemukan di PATH.")
    print("Pasang FFmpeg, buka terminal baru, lalu jalankan start-all.bat lagi.")
else:
    print("FFmpeg dan FFprobe ditemukan.")
