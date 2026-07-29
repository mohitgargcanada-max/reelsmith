# Reelsmith

**by Makerz & Marvelz** — created by [Mohit Garg](https://github.com/mohitgargcanada-max) (Cofounder)

A local-first, CPU-only voice-cloning and Instagram Reel production studio. Clone a voice from a short
reference clip, turn a script into narration, drop in product photos or clips, and render a captioned,
1080x1920 Reel with music — all running on your own machine, no cloud API calls for the generation itself.

## Why local-first

Everything that touches your voice and your media runs on your own hardware. No reference audio or footage
is ever uploaded anywhere as part of using this tool. The only optional exception is script drafting, which
can call the OpenRouter API if you choose to enable it (bring your own key).

## Features

- **Voice cloning** on CPU via [Resemble AI's Chatterbox TTS](https://github.com/resemble-ai/chatterbox) - no GPU required.
- **Mood presets** (neutral / warm / energetic / calm / story / urgent) that tune delivery pacing and expressiveness.
- **Reel rendering**: photos and video clips scaled to 1080x1920 with Ken Burns motion, burned-in wrapped
  captions, a subtle bloom/glow grade, and your cloned voice track - assembled with ffmpeg.
- **Batch pipeline** (`batch_reel.py`): point it at a job folder (brief, mood, reference voice, script, photos)
  and it drives the whole thing end-to-end - optionally drafting the script with a free OpenRouter model,
  with an optional stronger model as a reviewer/polish pass.
- **Original ambient music** (`ambient_music.py`): synthesizes a mood-matched background bed from scratch
  (no samples, no licensing questions) and mixes it under the voice track at a calibrated, audible-but-subtle level.
- **Content-hash caching**: regenerating the same reference + text + mood + settings reuses the cached clip
  instead of re-running CPU inference.
- **Web UI** for interactive single-reel work, alongside the CLI batch tool for repeatable production.

## Architecture

```
app/studio_app.py         FastAPI server: voice generation + reel rendering + job queue
app/batch_reel.py         CLI client: job-folder -> voice -> render -> ready-to-post MP4 + caption
app/ambient_music.py      Procedural mood-matched ambient music generator/mixer
app/clone_voice_chatterbox.py   Chatterbox TTS wrapper (model load, chunking, generation)
app/studio_static/        Web UI (vanilla HTML/JS)
jobs/_template/           Starting point for a new reel job folder
```

## Requirements

- Python 3.11
- [ffmpeg](https://ffmpeg.org/) on your `PATH`
- ~8GB+ RAM recommended for the Chatterbox model
- Linux, macOS, or Windows via WSL2 (Chatterbox has been run here inside Ubuntu-22.04 under WSL2; the
  render/CLI side works from Windows directly since it's just an HTTP client)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

## Usage

1. **Record a reference clip** - 20-40 seconds, one speaker, clean audio, natural delivery, explicit consent
   from whoever's voice it is. Drop it in `input/`.

2. **Start the studio**:

   ```bash
   python app/studio_app.py
   ```

   The first request loads the model (a couple of minutes on CPU) - keep the process running so later
   generations reuse the already-loaded model instead of reloading it each time.

3. **Either**:
   - Open `http://127.0.0.1:7870` for the interactive UI, or
   - Copy `jobs/_template/` to a new folder, fill in `brief.txt` / `mood.txt` / `reference.txt` / `script.txt`
     (or leave `script.txt` empty to have OpenRouter draft it - see `jobs/README.md`) and your photos/clips in
     `images/`, then run:

     ```bash
     python app/batch_reel.py jobs/your_job_name
     ```

4. Find the finished reel and caption text in `ready_to_post/your_job_name/`.

5. **Optional - add music**:

   ```bash
   python app/ambient_music.py ready_to_post/your_job_name/reel.mp4 warm
   ```

Full job-folder format and OpenRouter scripting options are documented in `jobs/README.md`.

## Acknowledgments / third-party components

This project builds on:

- [Chatterbox TTS](https://github.com/resemble-ai/chatterbox) (Resemble AI) - the voice cloning engine.
- [FFmpeg](https://ffmpeg.org/) - all video/audio rendering and mixing.
- [FastAPI](https://fastapi.tiangolo.com/) / [Uvicorn](https://www.uvicorn.org/) - the local web server.
- [PyTorch](https://pytorch.org/) / [torchaudio](https://pytorch.org/audio/) - model runtime.
- [OpenRouter](https://openrouter.ai/) - optional third-party API for AI script drafting (not required to
  use the core tool; brings your own key).

None of this project's own code was copied from another repository - the above are used as installed
dependencies/APIs under their own licenses, not vendored code.

## License

MIT - see `LICENSE`. Chatterbox TTS, PyTorch, and other dependencies carry their own licenses; check their
repositories before commercial redistribution of model weights.

## A note on what this repo does not include

No voice reference audio, no generated reels, no product photos, and no business content are included in
this repository - only the tool itself. `jobs/_template/` is a placeholder with instructions, not real data.
