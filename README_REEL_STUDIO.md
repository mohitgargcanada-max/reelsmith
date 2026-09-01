# Reel Studio Voice Engine

Local-first voice generation scaffold for Reel Studio.

## What is built

- Pocket TTS is the preferred CPU engine when `pocket_tts` is installed.
- Chatterbox remains available as fallback / quality mode when installed.
- Long text goes through a shared chunking pipeline before it reaches either engine.
- The frontend exposes engine choice, reference audio path, text, and generation status.
- Target mood presets adjust supported engine knobs such as temperature, exaggeration, guidance weight, and speed.

## Run

```powershell
.\.venv\Scripts\python.exe app.py
```

Or with any Python 3.10+ interpreter:

```powershell
python app.py
```

Open `http://127.0.0.1:8787`.

If the Windows `python` launcher is blocked or points to the Store alias, use the bundled runtime:

```powershell
C:\Users\mohit\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe app.py
```

## Optional engines

Pocket TTS:

```powershell
pip install pocket-tts
```

Chatterbox depends on the package/repo you choose to install. The adapter is intentionally lazy and reports a clear unavailable status until a compatible module is present.

Current scaffold status: the app boots without either heavy dependency installed, then reports engine availability from `/api/engines`.

Mood presets are served from `/api/moods`. Engine adapters filter unsupported options before calling the installed TTS API.

## Verify

```powershell
python -m unittest discover -s tests
```
