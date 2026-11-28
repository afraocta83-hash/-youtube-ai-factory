# LERRY CLIPPER — Windows Local Runtime

This is the supported first-run path for the local-PC architecture. No VPS, Ubuntu, Docker, public tunnel, or cloud Master is required.

## Requirements

- Windows 10/11 64-bit.
- Python 3.11 or 3.12.
- Node.js 20 LTS.
- FFmpeg including both `ffmpeg.exe` and `ffprobe.exe` on PATH.
- Internet access for the first dependency/model install and authorized source acquisition.
- Recommended: 16 GB RAM; 8 GB may work with slower processing. Keep only one Worker process.

Install FFmpeg (one supported Windows package-manager option):

```powershell
winget install --id Gyan.FFmpeg.Shared -e
```

Close and reopen terminals after installation, then verify:

```powershell
ffmpeg -version
ffprobe -version
```

## Start

From the repository root, double-click `services/local/start-all.bat`.

The launcher:
1. Creates `.env.local` with random local-only Master and Worker tokens if it does not exist.
2. Creates local database, artifact, and temporary-work directories under `data/`.
3. Installs the Python and Node dependencies.
4. Starts FastAPI Master on `127.0.0.1:8000`.
5. Starts the seven-stage Worker on the same PC.
6. Starts the Next.js dashboard on `127.0.0.1:3000`.

Open `http://127.0.0.1:3000/clipper`. After all three windows are running, execute `python services/local/smoke-test.py` from the repository root to verify Master, Worker heartbeat, and dashboard telemetry. The first Worker run downloads the Faster-Whisper tiny model; allow it to finish. The first transcription can take longer while the model loads. Install Ollama for Windows, then download the default local model with `ollama pull qwen3:4b`. Ollama is the primary semantic Highlight Agent and runs on this PC without an API key. Its default OpenAI-compatible endpoint is `http://127.0.0.1:11434/v1`; set `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in `.env.local` only if you use a different local endpoint or model. Groq is the cloud fallback when its API key is configured; local speech-density scoring is the final fallback. If Ollama is unavailable, the Worker logs the failure and continues to the next fallback.

## Local architecture

- Dashboard: Next.js on this PC.
- Master: FastAPI + SQLite on this PC.
- Worker: one CPU Worker process on this PC.
- Shared artifacts: `data/artifacts/`; temporary source/audio/render files: `data/work/`.
- All services bind to loopback; they are not exposed to the LAN or public internet.

The Master and Worker share the artifact directory, so large MP4 files are copied on the local disk rather than buffered through HTTP multipart uploads. Do not move only one service to another machine without changing this shared-storage design.

## Seven staff

1. Source Agent — authorized source validation and acquisition.
2. Transcription Agent — Faster-Whisper speech-to-text.
3. Highlight Agent — Ollama local semantic selection first, Groq fallback, then local speech-density heuristic.
4. Editing Agent — FFmpeg cutting and vertical rendering.
5. Subtitle Agent — SRT generation and burn-in.
6. Thumbnail Agent — representative frame extraction.
7. QC Agent — FFprobe checks and full FFmpeg decode validation.

Ollama and Groq are shared reasoning engines used by the Highlight Agent, not seven separate AI services. Do not put API keys in browser code or commit `.env.local`.

Live agent status is available from the local Master at `GET /agents` (Master token required). Per-job agent status is included in `GET /jobs/{job_id}`.

## Safety and limits

- Only process videos you own or have permission to download, edit, and publish. Public availability does not establish reuse rights; follow platform terms and access controls.
- The first version supports HTTPS YouTube URLs only.
- Default source size limit: 2 GB; queue limit: 3 active/queued jobs; Worker concurrency: 1; maximum output: 5 clips.
- Output target is H.264 MP4, 1080x1920, 15–60 seconds, AAC audio, SRT, thumbnail, metadata JSON, and QC JSON.
- Center crop is used; face-aware reframing is not implemented. Highlight ranking is heuristic. Owner must inspect every clip.
- No automatic YouTube upload is enabled. Owner review and separate upload action remain required.
- Keep `.env.local` private. Do not paste its tokens into chat or commit it.
- The PC must remain powered on and connected while processing. Closing the Worker window stops processing.

## Stop and restart

Close the three terminal windows named Lerry Master, Lerry Worker, and Lerry Dashboard. To restart, run `start-all.bat` again. Jobs already queued remain in the local SQLite database.
