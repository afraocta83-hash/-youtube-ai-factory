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

if not ENV_FILE.exists():
    ENV_FILE.write_text(
        "\n".join([
            "# Generated locally. Keep this file private; it is ignored by Git.",
            "CLIPPER_MASTER_URL=http://127.0.0.1:8000",
            f"CLIPPER_API_TOKEN={secrets.token_urlsafe(40)}",
            f"CLIPPER_WORKER_TOKEN={secrets.token_urlsafe(40)}",
            f"CLIPPER_DB_PATH={DATA / 'clipper.sqlite3'}",
            f"CLIPPER_ARTIFACT_DIR={DATA / 'artifacts'}",
            f"CLIPPER_WORK_DIR={DATA / 'work'}",
            "CLIPPER_WHISPER_MODEL=tiny",
            "GROQ_API_KEY=",
            "GROQ_MODEL=openai/gpt-oss-120b",
            "CLIPPER_MAX_CLIPS=5",
            "CLIPPER_MAX_SOURCE_GB=2",
            "CLIPPER_POLL_SECONDS=5",
            "CLIPPER_MAX_QUEUED_JOBS=3",
            "",
        ]),
        encoding="utf-8",
    )
    print("File .env.local dibuat dengan token lokal acak.")
else:
    print("File .env.local sudah ada; tidak ditimpa.")

print(f"Project: {ROOT}")
print(f"Python: {sys.version.split()[0]}")
missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
if missing:
    print("PERLU INSTALASI: " + ", ".join(missing) + " belum ditemukan di PATH.")
    print("Pasang FFmpeg, buka terminal baru, lalu jalankan start-all.bat lagi.")
else:
    print("FFmpeg dan FFprobe ditemukan.")
