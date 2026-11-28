# Lerry Clipper Worker — Local Windows

One local CPU Worker executes seven sequential staff stages. It polls the local Master, acquires only owner-authorized sources, transcribes with Faster-Whisper tiny (CPU/int8), uses Groq semantic highlight selection when a key is configured (otherwise speech-density fallback), renders up to five vertical MP4s, creates subtitles and thumbnails, and runs technical QC.

## Run from repository root

```powershell
python -m pip install -r services/worker/requirements.txt
cd services/worker
python worker.py
```

The Worker loads the repository-root `.env.local`. The recommended launcher is `services/local/start-all.bat`.

## Configuration

- `CLIPPER_MASTER_URL`: defaults to `http://127.0.0.1:8000`.
- `CLIPPER_WORKER_TOKEN`: local Worker credential.
- `CLIPPER_WHISPER_MODEL`: defaults to `tiny`.
- `CLIPPER_MAX_CLIPS`: defaults to 5 (hard cap 5).
- `CLIPPER_POLL_SECONDS`: defaults to 5.
- `CLIPPER_WORK_DIR`: temporary work directory.
- `CLIPPER_ARTIFACT_DIR`: shared artifact directory; must match the Master path.
- `CLIPPER_MAX_SOURCE_GB`: source-size cap, defaults to 2 GB.

## Seven staff stages

Source → Transcription → Highlight → Editing → Subtitle → Thumbnail → QC. Agent state is sent to Master heartbeat and per-job status endpoints. Artifacts are copied to the shared local disk rather than sent through multipart HTTP, avoiding large MP4 memory buffers.

## Limitations

- Highlight ranking uses the shared Groq reasoning engine when `GROQ_API_KEY` is configured; otherwise it falls back to a deterministic speech-density heuristic. The fallback is not semantic AI judgment.
- Vertical framing is centered, not face-aware.
- Captions are sentence-level, not karaoke word-by-word.
- QC checks technical validity; owner must inspect editorial quality and rights.
- Keep one Worker process and one active job at a time on a typical PC.
