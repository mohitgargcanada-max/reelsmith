#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE_URL = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL = "eleven_multilingual_v2"

# Mirrors the local Chatterbox mood vocabulary (reel_studio/moods.py) so config.json's
# "mood_preset" field drives the same emotional intent on either engine. ElevenLabs has no
# per-mood clone concept - one clone, delivery varies via stability (lower = more
# expressive/variable) and style (higher = more exaggerated). similarity_boost stays fairly
# high and mood-independent since we always want it to sound like her regardless of mood.
ELEVENLABS_MOOD_SETTINGS = {
    "neutral": {"stability": 0.55, "style": 0.15, "similarity_boost": 0.80},
    "warm": {"stability": 0.60, "style": 0.25, "similarity_boost": 0.80},
    "energetic": {"stability": 0.35, "style": 0.45, "similarity_boost": 0.75},
    "calm": {"stability": 0.70, "style": 0.10, "similarity_boost": 0.82},
    "story": {"stability": 0.40, "style": 0.40, "similarity_boost": 0.78},
    "urgent": {"stability": 0.30, "style": 0.50, "similarity_boost": 0.75},
}


class CloudVoiceError(RuntimeError):
    pass


def _multipart(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    for field_name, path in files:
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        header = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
        parts.append(header + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def create_voice(api_key: str, name: str, reference_audio_paths: list[Path]) -> str:
    fields = {"name": name, "remove_background_noise": "false"}
    files = [("files", p) for p in reference_audio_paths]
    body, content_type = _multipart(fields, files)
    req = urllib.request.Request(
        f"{BASE_URL}/voices/add", data=body, method="POST",
        headers={"xi-api-key": api_key, "Content-Type": content_type},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise CloudVoiceError(f"ElevenLabs voice creation failed ({exc.code}): {detail}") from exc
    voice_id = payload.get("voice_id")
    if not voice_id:
        raise CloudVoiceError(f"No voice_id in response: {payload}")
    return voice_id


def generate_speech(
    api_key: str,
    voice_id: str,
    text: str,
    output: Path,
    model: str = DEFAULT_MODEL,
    mood: str = "neutral",
    stability: float | None = None,
    similarity_boost: float | None = None,
    style: float | None = None,
) -> None:
    settings = ELEVENLABS_MOOD_SETTINGS.get(mood, ELEVENLABS_MOOD_SETTINGS["neutral"])
    body = {
        "text": text,
        "model_id": model,
        "voice_settings": {
            "stability": stability if stability is not None else settings["stability"],
            "similarity_boost": similarity_boost if similarity_boost is not None else settings["similarity_boost"],
            "style": style if style is not None else settings["style"],
        },
    }
    req = urllib.request.Request(
        f"{BASE_URL}/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            output.write_bytes(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise CloudVoiceError(f"ElevenLabs TTS failed ({exc.code}): {detail}") from exc


def get_or_create_voice_id(api_key: str, name: str, reference_audio_paths: list[Path], cache_file: Path) -> str:
    cache: dict[str, str] = {}
    if cache_file.exists():
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    if name in cache:
        return cache[name]
    voice_id = create_voice(api_key, name, reference_audio_paths)
    cache[name] = voice_id
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    return voice_id


def main() -> int:
    parser = argparse.ArgumentParser(description="Clone a voice and generate speech via ElevenLabs.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    clone = sub.add_parser("clone", help="Create (or reuse a cached) cloned voice from reference audio")
    clone.add_argument("name")
    clone.add_argument("reference_audio", nargs="+")
    clone.add_argument("--cache-file", default="input/.elevenlabs_voice_ids.json")

    speak = sub.add_parser("speak", help="Generate speech with an existing voice_id")
    speak.add_argument("voice_id")
    speak.add_argument("text")
    speak.add_argument("output")

    args = parser.parse_args()

    import os
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        print("ERROR: set ELEVENLABS_API_KEY", file=sys.stderr)
        return 1

    try:
        if args.cmd == "clone":
            voice_id = get_or_create_voice_id(
                api_key, args.name, [Path(p) for p in args.reference_audio], Path(args.cache_file)
            )
            print(voice_id)
        elif args.cmd == "speak":
            generate_speech(api_key, args.voice_id, args.text, Path(args.output))
            print(f"Wrote {args.output}")
    except CloudVoiceError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
