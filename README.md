# LERRY CLIPPER — Local YouTube Shorts Studio

Lerry Clipper runs on the owner's Windows PC. Paste an authorized source URL, submit one job, and the local seven-stage Worker pipeline prepares up to five vertical Shorts for owner review.

## Owner workflow

1. Open `http://127.0.0.1:3000/clipper`.
2. Paste a YouTube HTTPS URL for a video you own or are authorized to download, edit, and publish.
3. Confirm usage rights and submit.
4. Watch the seven staff progress: Source, Transcription, Highlight, Editing, Subtitle, Thumbnail, and QC.
5. Review MP4, thumbnail, SRT subtitles, metadata, and QC report.
6. Approve and publish manually. No automatic upload is performed.

## Local Windows architecture

- **Dashboard:** Next.js, local browser only.
- **Master:** FastAPI + SQLite job queue on the same PC.
- **Worker:** one CPU process on the same PC.
- **AI transcription:** Faster-Whisper tiny, CPU/int8.
- **Highlight selection:** deterministic speech-density heuristic.
- **Editing/rendering:** FFmpeg + FFprobe.
- **Artifacts:** shared local disk under `data/artifacts/`.
- **Temporary files:** `data/work/`, removed when a job finishes or fails.

No VPS, Ubuntu, Docker, public tunnel, or paid hosting is required for the local setup. Keep the PC powered on while jobs run.

## First run

Requirements: Windows 10/11, Python 3.11 or 3.12, Node.js 20 LTS, and FFmpeg with `ffmpeg` + `ffprobe` on PATH.

1. Install FFmpeg if needed: `winget install --id Gyan.FFmpeg.Shared -e`.
2. Reopen the terminal after installation.
3. Double-click `services/local/start-all.bat` from the repository.
4. Open `http://127.0.0.1:3000/clipper`.

The launcher generates a private `.env.local` with random local tokens, installs dependencies, creates local storage, and starts Master, Worker, and Dashboard. Full setup and troubleshooting: [services/local/README.md](services/local/README.md).

## Seven staff and engines

| Staff | Engine / skill | Output |
|---|---|---|
| Source Agent | yt-dlp + FFprobe | Validated source |
| Transcription Agent | Faster-Whisper tiny | Transcript + timestamps |
| Highlight Agent | Groq semantic selection when configured; local heuristic fallback | Up to five candidate ranges |
| Editing Agent | FFmpeg / libx264 | Vertical H.264 MP4 |
| Subtitle Agent | Transcript + SRT | Burned-in captions + SRT |
| Thumbnail Agent | FFmpeg frame extraction | JPG thumbnail |
| QC Agent | FFprobe + full FFmpeg decode | QC JSON report |

The seven staff are stages inside one Worker process, not seven separate AI servers. Groq is not required for this deterministic local pipeline. Semantic highlight selection, face-aware reframing, and karaoke word highlighting are not yet implemented.

## Output

- Up to five candidate clips.
- 9:16, 1080x1920 target.
- 15–60 seconds per clip.
- H.264 MP4 + AAC audio.
- Burned-in subtitles + SRT.
- Thumbnail JPG.
- Publication metadata JSON (title, description, hashtags) + technical QC JSON.
- Owner review required before publication.

## Local endpoints

- Dashboard: `http://127.0.0.1:3000/clipper`
- Master health: `http://127.0.0.1:8000/health`
- Master agent telemetry: `GET http://127.0.0.1:8000/agents` (Bearer Master token)
- Per-job status: `GET http://127.0.0.1:8000/jobs/{job_id}` (Bearer Master token)

## Safety and limitations

Only process sources you own or have permission to download, edit, and publish. A public URL does not grant reuse rights; follow platform terms and access controls. This first release accepts HTTPS YouTube URLs only. Center crop is used rather than face-aware reframing. Highlight ranking is heuristic and may miss visual-only moments or cut a thought mid-context. QC is technical, not editorial or copyright approval. Inspect every clip before publishing.

Keep `.env.local` private. It is ignored by Git. Do not paste tokens into chat or commit them. The local services bind to loopback and are not exposed to the LAN or public internet.
