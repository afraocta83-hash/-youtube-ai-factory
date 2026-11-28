# Lerry Clipper — Local Windows Architecture

## Decision

The supported initial deployment is one Windows PC. There are no VPS nodes, no Ubuntu host, and no Docker requirement. The dashboard, Master, SQLite database, Worker, transcription, FFmpeg rendering, and artifact storage run locally.

## Components

1. Next.js dashboard at `127.0.0.1:3000`.
2. FastAPI Master at `127.0.0.1:8000`.
3. SQLite queue at `data/clipper.sqlite3`.
4. One CPU Worker polling Master.
5. Faster-Whisper tiny for speech transcription.
6. Speech-density heuristic for candidate highlight selection.
7. FFmpeg/FFprobe for 9:16 rendering, subtitles, thumbnail, and QC.
8. Shared artifacts at `data/artifacts/{job_id}/`.
9. Temporary files at `data/work/`, cleaned after each job.

## Seven-stage pipeline

| Stage | Responsibility | Runtime |
|---|---|---|
| Source Agent | Validate and acquire authorized source | yt-dlp + FFprobe |
| Transcription Agent | Speech-to-text and timestamps | Faster-Whisper |
| Highlight Agent | Rank coherent speech-rich windows | Local Python heuristic |
| Editing Agent | Cut and encode vertical video | FFmpeg |
| Subtitle Agent | Generate SRT and burn captions | Python + FFmpeg/libass |
| Thumbnail Agent | Extract representative frame | FFmpeg |
| QC Agent | Probe streams and full decode | FFprobe + FFmpeg |

These are seven logical staff stages inside one Worker process, not seven independent model servers. This keeps CPU/RAM requirements lower and avoids new hosting costs.

## Local security

- Master and dashboard bind to loopback.
- Master and Worker use separate random bearer tokens stored in root `.env.local`.
- `.env.local` is ignored by Git.
- Artifact names and job IDs are validated.
- Job intake requires an explicit rights confirmation.
- Owner review is mandatory; automatic publication is disabled.

## Run

Use `services/local/start-all.bat`. It bootstraps local secrets and storage, installs dependencies, and starts Master, Worker, and Dashboard. See [local runtime guide](../services/local/README.md).

## Acceptance criteria

- Master health responds on loopback.
- Worker heartbeat shows all seven staff.
- Owner can submit a permitted YouTube source.
- Job progresses through all seven stages.
- Up to five MP4s, SRTs, thumbnails, metadata, and QC report are stored locally.
- QC confirms H.264, 1080x1920, AAC, 15–60 seconds, non-empty file, and full decode.
- Dashboard displays per-agent progress and the owner reviews outputs before publication.

A real-source acceptance run is still required before calling the full machine production-ready.
