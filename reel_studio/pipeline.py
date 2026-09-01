from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from reel_studio.audio import stitch_wavs
from reel_studio.engines.registry import EngineRegistry
from reel_studio.moods import resolve_mood
from reel_studio.text_pipeline import chunk_text


OUTPUT_DIR = Path("outputs")


@dataclass(frozen=True)
class GenerationRequest:
    text: str
    reference_audio: Path
    engine: str = "pocket"
    mood: str = "neutral"
    max_chars: int = 420
    output_name: str = "reel_studio_output.wav"

    @classmethod
    def from_payload(cls, payload: dict) -> "GenerationRequest":
        text = str(payload.get("text", "")).strip()
        reference_audio_raw = str(payload.get("referenceAudio", "")).strip()
        reference_audio = Path(reference_audio_raw)
        engine = str(payload.get("engine", "pocket")).strip() or "pocket"
        mood = str(payload.get("mood", "neutral")).strip() or "neutral"
        output_name = str(payload.get("outputName", "reel_studio_output.wav")).strip() or "reel_studio_output.wav"
        max_chars = int(payload.get("maxChars", 420))
        if not text:
            raise ValueError("text is required")
        if not reference_audio_raw:
            raise ValueError("referenceAudio is required")
        return cls(text=text, reference_audio=reference_audio, engine=engine, mood=mood, max_chars=max_chars, output_name=output_name)


def generate_audio(request: GenerationRequest, registry: EngineRegistry) -> dict:
    chunks = chunk_text(request.text, request.max_chars)
    engine = registry.get(request.engine)
    mood, options = resolve_mood(request.mood)
    started = perf_counter()
    output_path = OUTPUT_DIR / _safe_wav_name(request.output_name)

    if not engine.is_available():
        return {
            "ok": False,
            "engine": engine.name,
            "mood": mood,
            "chunks": len(chunks),
            "error": engine.unavailable_reason(),
        }

    with TemporaryDirectory(prefix="reel-studio-") as tmp:
        chunk_paths = []
        voice = engine.load_voice(request.reference_audio)
        for index, text in enumerate(chunks, start=1):
            chunk_path = Path(tmp) / f"chunk-{index:04d}.wav"
            engine.generate_chunk(text, voice, chunk_path, options)
            chunk_paths.append(chunk_path)
        stitched = stitch_wavs(chunk_paths, output_path)

    return {
        "ok": True,
        "engine": engine.name,
        "mood": mood,
        "settings": options,
        "chunks": len(chunks),
        "output": str(stitched.resolve()),
        "outputUrl": f"/outputs/{stitched.name}",
        "seconds": round(perf_counter() - started, 2),
    }


def _safe_wav_name(name: str) -> str:
    cleaned = "".join(ch for ch in name if ch.isalnum() or ch in ("-", "_", ".")).strip(".")
    if not cleaned:
        cleaned = "reel_studio_output.wav"
    if not cleaned.lower().endswith(".wav"):
        cleaned += ".wav"
    return cleaned
