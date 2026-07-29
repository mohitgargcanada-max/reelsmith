#!/usr/bin/env python3
import argparse
import json
import logging
import os
import random
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("VOICE_CLONING_ROOT", "/mnt/c/Users/Mohit/cloning"))
LOG_DIR = ROOT / "logs"
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"
MODEL_CACHE = ROOT / "models" / "chatterbox"
DEFAULT_TEXT = "This is a local voice-cloning test for our Instagram content workflow."
MAX_TEXT_CHARS = 220


class AppError(Exception):
    pass


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=LOG_DIR / "chatterbox-cli.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    logging.info("run: %s", " ".join(cmd))
    return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def ffprobe(path: Path) -> dict:
    try:
        result = run([
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(path),
        ])
        return json.loads(result.stdout)
    except Exception as exc:
        raise AppError(f"FFprobe validation failed for {path}: {exc}") from exc


def duration_seconds(path: Path) -> float:
    data = ffprobe(path)
    return float(data.get("format", {}).get("duration", 0.0))


def prepare_reference(reference: Path, work_dir: Path) -> Path:
    if not reference.exists():
        raise AppError(f"Reference audio not found: {reference}")
    if reference.suffix.lower() not in {".wav", ".mp3", ".m4a"}:
        raise AppError("Reference audio must be WAV, MP3, or M4A")
    if duration_seconds(reference) < 3:
        raise AppError("Reference audio is too short; provide 20-40 seconds of clean speech")
    out = work_dir / "reference_chatterbox_24k.wav"
    run([
        "ffmpeg", "-y", "-i", str(reference),
        "-ac", "1", "-ar", "24000", "-sample_fmt", "s16",
        "-af", "silenceremove=start_periods=1:start_duration=0.2:start_threshold=-45dB,"
               "areverse,silenceremove=start_periods=1:start_duration=0.2:start_threshold=-45dB,"
               "areverse",
        str(out),
    ])
    if duration_seconds(out) < 3:
        raise AppError("Prepared reference audio is too short after trimming")
    return out


def set_seed(seed: int | None) -> None:
    if seed is None:
        return
    import numpy as np
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def load_model():
    os.environ.setdefault("HF_HOME", str(MODEL_CACHE))
    os.environ.setdefault("TRANSFORMERS_CACHE", str(MODEL_CACHE))
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from chatterbox.tts import ChatterboxTTS

    return ChatterboxTTS.from_pretrained(device="cpu")


def generate_audio(
    reference: Path,
    text: str,
    output: Path,
    overwrite: bool = False,
    exaggeration: float = 0.5,
    cfg_weight: float = 0.5,
    seed: int | None = None,
    model=None,
) -> dict:
    if not text.strip():
        raise AppError("Narration text is required")
    if len(text.strip()) > MAX_TEXT_CHARS:
        raise AppError(f"Text is too long for CPU generation. Use {MAX_TEXT_CHARS} characters or less for each clip.")
    output = output.resolve()
    if output.exists() and not overwrite:
        raise AppError(f"Output exists; pass --overwrite to replace: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(OUTPUT_DIR)) as tmp_s:
        prepared = prepare_reference(reference.resolve(), Path(tmp_s))
        import torch
        import torchaudio as ta

        if torch.cuda.is_available():
            raise AppError("CUDA unexpectedly available; this setup must remain CPU-only")
        set_seed(seed)
        load_start = time.perf_counter()
        model = model or load_model()
        load_seconds = time.perf_counter() - load_start
        gen_start = time.perf_counter()
        wav = model.generate(
            text,
            audio_prompt_path=str(prepared),
            exaggeration=exaggeration,
            cfg_weight=cfg_weight,
        )
        generation_seconds = time.perf_counter() - gen_start
        ta.save(str(output), wav, model.sr)
    probe = ffprobe(output)
    output_duration = float(probe.get("format", {}).get("duration", 0.0))
    peak_ram_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    return {
        "output": str(output),
        "model_load_seconds": round(load_seconds, 3),
        "generation_seconds": round(generation_seconds, 3),
        "output_duration_seconds": round(output_duration, 3),
        "peak_observable_ram_mb": round(peak_ram_mb, 1),
        "output_size_bytes": output.stat().st_size,
        "sample_rate": getattr(model, "sr", None),
    }


def main() -> int:
    setup_logging()
    parser = argparse.ArgumentParser(description="CPU-only Chatterbox English voice cloning")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--exaggeration", type=float, default=0.5)
    parser.add_argument("--cfg-weight", type=float, default=0.5)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    try:
        metrics = generate_audio(
            reference=Path(args.reference),
            text=args.text,
            output=Path(args.output),
            overwrite=args.overwrite,
            exaggeration=args.exaggeration,
            cfg_weight=args.cfg_weight,
            seed=args.seed,
        )
        print(json.dumps(metrics, indent=2))
        return 0
    except Exception as exc:
        logging.exception("generation failed")
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
