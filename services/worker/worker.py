import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env.local")
MASTER_URL = os.getenv("CLIPPER_MASTER_URL", "http://127.0.0.1:8000").rstrip("/")
WORKER_TOKEN = os.getenv("CLIPPER_WORKER_TOKEN", "")
POLL_SECONDS = max(2, int(os.getenv("CLIPPER_POLL_SECONDS", "5")))
OUTPUT_DIR = Path(os.getenv("CLIPPER_WORK_DIR", str(ROOT / "work")))
ARTIFACT_DIR = Path(os.getenv("CLIPPER_ARTIFACT_DIR", str(ROOT / "artifacts")))
MAX_CLIPS = min(5, max(1, int(os.getenv("CLIPPER_MAX_CLIPS", "5"))))
MODEL_SIZE = os.getenv("CLIPPER_WHISPER_MODEL", "tiny")
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or os.getenv("GROQ_API_KEY2") or os.getenv("GROQ_API_KEY3") or ""
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
LAST_HIGHLIGHT_ENGINE = "local heuristic"
LAST_PUBLICATION_METADATA: dict | None = None
MAX_SOURCE_GB = float(os.getenv("CLIPPER_MAX_SOURCE_GB", "2"))
MAX_ARTIFACT_BYTES = int(os.getenv("CLIPPER_MAX_ARTIFACT_BYTES", str(500 * 1024 * 1024)))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"Authorization": f"Bearer {WORKER_TOKEN}"}
SESSION = requests.Session()
WHISPER = None
AGENT_NAMES = ["Source Agent", "Transcription Agent", "Highlight Agent", "Editing Agent", "Subtitle Agent", "Thumbnail Agent", "QC Agent"]
AGENTS = {name: {"status": "idle", "progress": 0, "message": "Menunggu tugas"} for name in AGENT_NAMES}
CURRENT_JOB = None


def run(command: list[str], timeout: int = 3600) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    return result.stdout.strip()


def heartbeat():
    try:
        SESSION.post(f"{MASTER_URL}/worker/heartbeat", headers=HEADERS,
                     json={"current_job": CURRENT_JOB, "agents": AGENTS}, timeout=8).raise_for_status()
    except requests.RequestException as exc:
        print(f"Heartbeat gagal: {exc}", flush=True)


def set_agent(name: str, status: str, progress: int, message: str):
    AGENTS[name] = {"status": status, "progress": max(0, min(100, progress)), "message": message}
    heartbeat()


def update(job_id: str, status: str, progress: int, message: str, error: str | None = None,
           clips: list[dict] | None = None, qc_report: str | None = None,
           metadata_ref: str | None = None):
    payload: dict[str, Any] = {
        "status": status, "progress": progress, "message": message, "error": error,
        "agents": AGENTS,
    }
    if clips is not None:
        payload["result_json"] = json.dumps({"clips": clips, "qc_report": qc_report, "metadata": metadata_ref})
    response = SESSION.post(f"{MASTER_URL}/worker/jobs/{job_id}/status", headers=HEADERS, json=payload, timeout=30)
    response.raise_for_status()
    heartbeat()


def upload(job_id: str, path: Path) -> str:
    # On the local Windows setup, Master and Worker share the same disk.
    # Copying locally avoids buffering large MP4 files in an HTTP multipart request.
    target_dir = ARTIFACT_DIR / job_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / path.name
    if path.stat().st_size > MAX_ARTIFACT_BYTES:
        raise RuntimeError(f"Artifact {path.name} melewati batas ukuran lokal.")
    shutil.copy2(path, target)
    return f"/artifacts/{job_id}/{path.name}"


def get_whisper():
    global WHISPER
    if WHISPER is None:
        print(f"Memuat Faster-Whisper model={MODEL_SIZE} di CPU...", flush=True)
        WHISPER = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8", cpu_threads=2, num_workers=1)
    return WHISPER


def download_source(url: str, folder: Path) -> Path:
    template = str(folder / "source.%(ext)s")
    max_size = f"{MAX_SOURCE_GB:g}G"
    run([
        sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings", "--restrict-filenames",
        "--max-filesize", max_size, "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
        "--merge-output-format", "mp4", "-o", template, url,
    ], timeout=2400)
    candidates = [p for p in folder.glob("source.*") if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}]
    if not candidates:
        raise RuntimeError("Sumber tidak dapat diunduh atau formatnya tidak didukung.")
    source = candidates[0]
    if source.stat().st_size > MAX_SOURCE_GB * 1024**3:
        raise RuntimeError("Ukuran video sumber melewati batas konfigurasi lokal.")
    return source


def transcribe(source: Path):
    audio = source.parent / "audio.wav"
    run(["ffmpeg", "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", "-threads", "2", str(audio)], timeout=1200)
    segments, info = get_whisper().transcribe(str(audio), vad_filter=True, word_timestamps=False, beam_size=1)
    rows = []
    for seg in segments:
        text = re.sub(r"\s+", " ", seg.text).strip()
        if text:
            rows.append({"start": float(seg.start), "end": float(seg.end), "text": text})
    return rows, info.language


def choose_clips_heuristic(segments: list[dict], duration: float) -> list[tuple[float, float, list[dict]]]:
    if not segments:
        return []
    candidates = []
    cursor = 0.0
    while cursor < duration:
        end = min(cursor + 42.0, duration)
        if end - cursor >= 15:
            rows = [s for s in segments if s["end"] > cursor and s["start"] < end]
            words = sum(len(s["text"].split()) for s in rows)
            speech = sum(max(0, min(s["end"], end) - max(s["start"], cursor)) for s in rows)
            density = words / max(end - cursor, 1)
            score = density * 2.0 + min(speech / max(end - cursor, 1), 1.0)
            if words >= 18:
                candidates.append((score, cursor, end, rows))
        cursor += 21.0
    candidates.sort(reverse=True, key=lambda item: item[0])
    selected = []
    for score, start, end, rows in candidates:
        if all(abs(start - old[0]) > 30 for old in selected):
            selected.append((start, end, rows))
        if len(selected) >= MAX_CLIPS:
            break
    return sorted(selected, key=lambda item: item[0])


def request_semantic_highlights(provider: str, transcript_text: str, duration: float) -> dict:
    if provider == "Ollama":
        api_key, model = "", OLLAMA_MODEL
        endpoint = f"{OLLAMA_BASE_URL}/chat/completions"
    else:
        api_key, model = GROQ_API_KEY, GROQ_MODEL
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
    system_prompt = (
        "Lo adalah Larry, otak AI buat Lerry Clipper sekaligus editor YouTube Shorts yang jago. "
        "Pakai bahasa Indonesia sehari-hari yang gaul, santai, natural, dan gampang dipahami. "
        "Gaya ngobrol lo akrab dan to the point; boleh pakai kata gue/lo seperlunya, jangan kaku, "
        "jangan terlalu formal, dan jangan berlebihan memakai slang. "
        "Semua alasan pemilihan klip serta metadata YouTube (judul, deskripsi, hashtag) wajib berbahasa Indonesia "
        "dengan gaya santai. Istilah teknis boleh tetap dipakai kalau memang lebih jelas. "
        "Tugas lo memilih momen terbaik dari transkrip yang diberikan, bukan bikin cerita baru. "
        "Gunakan HANYA isi transkrip dan timestamp yang tersedia. Dilarang mengarang adegan, ucapan, "
        "fakta, konteks, atau timestamp. Jangan mengubah maksud pembicara. "
        "Pilih maksimal lima klip yang utuh dan menarik. Durasi tiap klip wajib 15 sampai 60 detik, "
        "mulai dekat bagian pembuka yang kuat dan berakhir di batas percakapan yang alami. "
        "Buat metadata YouTube yang jujur dan sesuai isi transkrip saja. "
        "Balas HANYA JSON valid dengan struktur ini: "
        "{\\\"clips\\\":[{\\\"start_seconds\\\":0,\\\"end_seconds\\\":30,\\\"reason\\\":\\\"alasan singkat dalam bahasa Indonesia santai\\\"}],"
        "\\\"publication\\\":{\\\"title\\\":\\\"judul Indonesia yang menarik\\\",\\\"description\\\":\\\"deskripsi Indonesia yang santai\\\",\\\"hashtags\\\":[\\\"#Shorts\\\"]}}. "
        "Jangan tambahkan markdown, code fence, atau teks di luar JSON. "
        f"Semua timestamp wajib berada dalam durasi sumber {duration:.2f} detik."
    )
    response = SESSION.post(
        endpoint,
        headers=({"Authorization": f"Bearer {api_key}"} if api_key else {}) | {"Content-Type": "application/json"},
        json={
            "model": model, "temperature": 0.1, "max_tokens": 1400,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Source duration: {duration:.2f} seconds. Transcript: {transcript_text}"}
            ]
        },
        timeout=55,
    )
    response.raise_for_status()
    return json.loads(response.json()["choices"][0]["message"]["content"])


def choose_clips(segments: list[dict], duration: float) -> list[tuple[float, float, list[dict]]]:
    global LAST_HIGHLIGHT_ENGINE, LAST_PUBLICATION_METADATA
    transcript = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"]} for s in segments]
    transcript_text = json.dumps(transcript, ensure_ascii=False)
    while len(transcript_text) > 14000 and transcript:
        transcript.pop()
        transcript_text = json.dumps(transcript, ensure_ascii=False)

    # Ollama is the primary local reasoning engine; no API key or cloud request is needed.
    providers = [("Ollama", OLLAMA_MODEL)]
    if GROQ_API_KEY:
        providers.append(("Groq", GROQ_MODEL))

    for provider, model in providers:
        try:
            data = request_semantic_highlights(provider, transcript_text, duration)
            publication = data.get("publication") or {}
            title = re.sub(r"\s+", " ", str(publication.get("title", ""))).strip()[:90]
            description = re.sub(r"\s+", " ", str(publication.get("description", ""))).strip()[:1200]
            hashtags = [tag for tag in publication.get("hashtags", []) if isinstance(tag, str) and re.fullmatch(r"#[A-Za-z0-9_]{2,30}", tag)][:8]
            if title and description and hashtags:
                LAST_PUBLICATION_METADATA = {"title": title, "description": description, "hashtags": hashtags}
            chosen = []
            for item in data.get("clips", [])[:MAX_CLIPS]:
                start = max(0.0, float(item["start_seconds"]))
                end = min(duration, float(item["end_seconds"]))
                if not 15 <= end - start <= 60:
                    continue
                rows = [s for s in segments if s["end"] > start and s["start"] < end]
                if not rows or any(abs(start - prior[0]) < 15 for prior in chosen):
                    continue
                chosen.append((start, end, rows))
            if chosen:
                LAST_HIGHLIGHT_ENGINE = f"{provider} semantic ({model})"
                return sorted(chosen, key=lambda item: item[0])
            print(f"{provider} tidak menghasilkan rentang klip valid; mencoba provider berikutnya.", flush=True)
        except Exception as exc:
            print(f"{provider} Highlight Agent gagal; mencoba provider berikutnya: {exc}", flush=True)

    LAST_HIGHLIGHT_ENGINE = "local speech-density heuristic"
    return choose_clips_heuristic(segments, duration)


def write_srt(rows: list[dict], start: float, end: float, path: Path):
    def stamp(seconds: float) -> str:
        ms = int(max(0, seconds) * 1000)
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    lines = []
    for i, row in enumerate(rows, 1):
        a, b = max(row["start"], start), min(row["end"], end)
        if b <= a:
            continue
        lines.extend([str(i), f"{stamp(a-start)} --> {stamp(b-start)}", row["text"], ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def render_clip(source: Path, rows: list[dict], start: float, end: float, index: int, folder: Path) -> tuple[Path, Path]:
    duration = end - start
    srt = folder / f"clip-{index:02}.srt"
    write_srt(rows, start, end, srt)
    output = folder / f"clip-{index:02}.mp4"
    filter_path = srt.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,eq=brightness=0.015:contrast=1.04:saturation=1.06,"
        "unsharp=5:5:0.35:3:3:0.15,"
        f"subtitles='{filter_path}':force_style='FontName=Arial,FontSize=18,"
        "Bold=1,Outline=2,Shadow=1,Alignment=2,MarginV=150,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00101010'"
    )
    run([
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{duration:.3f}",
        "-vf", vf, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-threads", "2",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output),
    ], timeout=2400)
    thumb = folder / f"thumbnail-{index:02}.jpg"
    run(["ffmpeg", "-y", "-ss", f"{min(3, duration/3):.2f}", "-i", str(output), "-frames:v", "1", "-q:v", "3", str(thumb)], timeout=180)
    return output, thumb


def qc_clip(path: Path, thumbnail: Path, subtitle: Path) -> dict:
    probe = json.loads(run([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate", "-show_entries",
        "format=duration", "-of", "json", str(path)
    ]))
    video = next((stream for stream in probe.get("streams", []) if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in probe.get("streams", []) if stream.get("codec_type") == "audio"), None)
    duration = float(probe.get("format", {}).get("duration", 0))
    checks = {
        "video_h264": bool(video and video.get("codec_name") == "h264"),
        "vertical_1080x1920": bool(video and video.get("width") == 1080 and video.get("height") == 1920),
        "audio_aac": bool(audio and audio.get("codec_name") == "aac"),
        "duration_15_to_60_seconds": 15 <= duration <= 60,
        "file_nonempty": path.is_file() and path.stat().st_size > 10000,
        "subtitle_file_nonempty": subtitle.is_file() and subtitle.stat().st_size > 10,
        "subtitle_has_timestamps": subtitle.is_file() and "-->" in subtitle.read_text(encoding="utf-8", errors="replace"),
        "thumbnail_nonempty": thumbnail.is_file() and thumbnail.stat().st_size > 1000,
    }
    if checks["thumbnail_nonempty"]:
        thumb_probe = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height", "-of", "json", str(thumbnail)]))
        thumb_stream = next(iter(thumb_probe.get("streams", [])), {})
        checks["thumbnail_jpeg"] = thumb_stream.get("codec_name") == "mjpeg"
    else:
        checks["thumbnail_jpeg"] = False
    run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], timeout=900)
    checks["decode_integrity"] = True
    if not all(checks.values()):
        raise RuntimeError(f"QC gagal untuk {path.name}: {checks}")
    return {"file": path.name, "duration_seconds": round(duration, 2), "checks": checks, "passed": True}


def fallback_publication_metadata(segments: list[dict], language: str) -> dict:
    joined = re.sub(r"\s+", " ", " ".join(item["text"] for item in segments)).strip()
    first_sentence = re.split(r"(?<=[.!?])\s+", joined, maxsplit=1)[0] if joined else "Cuplikan video"
    title = first_sentence[:87].rstrip(" ,;:-")
    if len(first_sentence) > 90:
        title += "…"
    description = joined[:1000].rstrip()
    hashtags = ["#Shorts", "#VideoClip", "#Highlights"]
    if language.lower().startswith("id"):
        hashtags = ["#Shorts", "#Cuplikan", "#VideoMenarik"]
    return {"title": title or "Cuplikan video", "description": description, "hashtags": hashtags}


def process(job: dict):
    global CURRENT_JOB, LAST_PUBLICATION_METADATA
    job_id, url = job["id"], job["source_url"]
    CURRENT_JOB = job_id
    LAST_PUBLICATION_METADATA = None
    set_agent("Source Agent", "working", 10, "Memeriksa dan mengambil sumber video.")
    update(job_id, "processing", 5, "Source Agent memeriksa sumber video yang telah dikonfirmasi.")
    try:
        with tempfile.TemporaryDirectory(prefix=f"lerry-{job_id[:8]}-", dir=OUTPUT_DIR) as temp:
            folder = Path(temp)
            source = download_source(url, folder)
            probe = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(source)]))
            duration = float(probe["format"]["duration"])
            if duration < 20:
                raise RuntimeError("Video sumber terlalu pendek untuk target klip.")
            set_agent("Source Agent", "done", 100, "Sumber valid dan siap diproses.")
            set_agent("Transcription Agent", "working", 10, "Mengekstrak audio dan membuat transkrip.")
            update(job_id, "processing", 18, "Transcription Agent mengubah audio menjadi teks bertimestamp.")
            segments, language = transcribe(source)
            if not segments:
                raise RuntimeError("Tidak ditemukan ucapan yang cukup untuk memilih momen otomatis.")
            set_agent("Transcription Agent", "done", 100, f"Transkrip selesai; bahasa terdeteksi: {language}.")
            set_agent("Highlight Agent", "working", 15, "Mencari kandidat momen dengan konteks dan kepadatan ucapan.")
            candidates = choose_clips(segments, duration)
            if not candidates:
                raise RuntimeError("Belum ada kandidat klip yang memenuhi ambang kualitas.")
            set_agent("Highlight Agent", "done", 100, f"{len(candidates)} kandidat dipilih dengan {LAST_HIGHLIGHT_ENGINE}.")
            set_agent("Editing Agent", "working", 0, "Memotong dan merender video vertikal.")
            set_agent("Subtitle Agent", "working", 0, "Menyusun subtitle dari transkrip.")
            set_agent("Thumbnail Agent", "working", 0, "Menyiapkan thumbnail dari hasil render.")
            metadata = {"source": url, "language": language, "clips": [], "qc": [], "selection_method": LAST_HIGHLIGHT_ENGINE}
            clips_for_dashboard = []
            for index, (start, end, rows) in enumerate(candidates, 1):
                pct = int((index - 1) / len(candidates) * 100)
                set_agent("Editing Agent", "working", pct, f"Merender klip {index}/{len(candidates)}.")
                set_agent("Subtitle Agent", "working", pct, f"Membuat subtitle klip {index}/{len(candidates)}.")
                update(job_id, "processing", min(82, 30 + index * 10), f"Editing dan Subtitle Agent merender klip {index} dari {len(candidates)}.")
                video, thumb = render_clip(source, rows, start, end, index, folder)
                set_agent("QC Agent", "working", int(index / len(candidates) * 100), f"Memeriksa MP4, subtitle, dan thumbnail klip {index}/{len(candidates)}.")
                subtitle_file = folder / f"clip-{index:02}.srt"
                qc = qc_clip(video, thumb, subtitle_file)
                metadata["qc"].append(qc)
                video_url = upload(job_id, video)
                thumb_url = upload(job_id, thumb)
                srt_url = upload(job_id, folder / f"clip-{index:02}.srt")
                clips_for_dashboard.append({"video": video_url, "thumbnail": thumb_url, "subtitles": srt_url})
                metadata["clips"].append({
                    "index": index, "start_seconds": round(start, 2), "end_seconds": round(end, 2),
                    "duration_seconds": round(end-start, 2), "video": video_url,
                    "thumbnail": thumb_url, "subtitles": srt_url
                })
                set_agent("Editing Agent", "working", int(index / len(candidates) * 100), f"Klip {index}/{len(candidates)} selesai.")
                set_agent("Subtitle Agent", "working", int(index / len(candidates) * 100), f"Subtitle klip {index}/{len(candidates)} selesai.")
                set_agent("Thumbnail Agent", "working", int(index / len(candidates) * 100), f"Thumbnail klip {index}/{len(candidates)} selesai.")
            set_agent("Editing Agent", "done", 100, "Semua video berhasil dirender.")
            set_agent("Subtitle Agent", "done", 100, "Semua subtitle berhasil dibuat.")
            set_agent("Thumbnail Agent", "done", 100, "Semua thumbnail berhasil dibuat.")
            metadata["publication"] = LAST_PUBLICATION_METADATA or fallback_publication_metadata(segments, language)
            metadata_path = folder / "metadata.json"
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            metadata_url = upload(job_id, metadata_path)
            set_agent("QC Agent", "working", 20, "Memvalidasi semua file dan laporan QC.")
            qc_path = folder / "qc-report.json"
            qc_path.write_text(json.dumps({"passed": all(item["passed"] for item in metadata["qc"]), "clips": metadata["qc"]}, ensure_ascii=False, indent=2), encoding="utf-8")
            qc_url = upload(job_id, qc_path)
            if not clips_for_dashboard or not all(item["passed"] for item in metadata["qc"]):
                raise RuntimeError("QC akhir gagal; hasil tidak diteruskan ke owner.")
            set_agent("QC Agent", "done", 100, "Semua klip lolos QC teknis.")
            update(job_id, "completed", 100, f"Selesai: {len(clips_for_dashboard)} klip lolos QC teknis. Menunggu pemeriksaan owner.",
                   clips=clips_for_dashboard, qc_report=qc_url, metadata_ref=metadata_url)
    except Exception as exc:
        shutil.rmtree(ARTIFACT_DIR / job_id, ignore_errors=True)
        for name, state in list(AGENTS.items()):
            if state["status"] == "working":
                set_agent(name, "error", state["progress"], str(exc)[:180])
        try:
            update(job_id, "failed", 0, "Produksi gagal. Periksa pesan error sebelum mencoba ulang.", error=str(exc)[:1200])
        except requests.RequestException as report_error:
            print(f"Gagal melaporkan error job: {report_error}", flush=True)
        raise
    finally:
        CURRENT_JOB = None
        AGENTS.update({name: {"status": "idle", "progress": 0, "message": "Menunggu tugas"} for name in AGENT_NAMES})
        heartbeat()


def heartbeat_loop():
    while True:
        heartbeat()
        time.sleep(10)


def main():
    if not WORKER_TOKEN:
        raise SystemExit("CLIPPER_WORKER_TOKEN belum diatur di .env.local. Jalankan services/local/start-all.bat.")
    missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
    if missing:
        raise SystemExit("Program belum ditemukan di PATH Windows: " + ", ".join(missing))
    print(f"Lerry Clipper Worker lokal aktif. Master={MASTER_URL}; model={MODEL_SIZE}; CPU=int8", flush=True)
    threading.Thread(target=heartbeat_loop, name="lerry-heartbeat", daemon=True).start()
    while True:
        try:
            heartbeat()
            response = SESSION.post(f"{MASTER_URL}/worker/jobs/claim", headers=HEADERS, timeout=20)
            response.raise_for_status()
            job = response.json().get("job")
            if job:
                print(f"Memproses job {job['id']}", flush=True)
                try:
                    process(job)
                except Exception as exc:
                    print(f"Job {job['id']} gagal: {exc}", flush=True)
            else:
                time.sleep(POLL_SECONDS)
        except Exception as exc:
            print(f"Master lokal belum merespons: {exc}", flush=True)
            time.sleep(max(POLL_SECONDS, 10))


if __name__ == "__main__":
    main()
