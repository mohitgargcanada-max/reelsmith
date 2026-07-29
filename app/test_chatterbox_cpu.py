#!/usr/bin/env python3
import argparse
import json
import time
from pathlib import Path

import torch
import torchaudio
import importlib.metadata as md

from clone_voice_chatterbox import DEFAULT_TEXT, MODEL_CACHE, OUTPUT_DIR, ffprobe, generate_audio, load_model


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference")
    parser.add_argument("--output", default=str(OUTPUT_DIR / "chatterbox-test.wav"))
    args = parser.parse_args()

    result = {
        "python_version": __import__("sys").version.split()[0],
        "pytorch_version": torch.__version__,
        "torchaudio_version": torchaudio.__version__,
        "cuda_available": torch.cuda.is_available(),
        "chatterbox_version": md.version("chatterbox-tts"),
        "model_cache": str(MODEL_CACHE),
    }
    start = time.perf_counter()
    model = load_model()
    result["model_loaded"] = True
    result["model_load_seconds"] = round(time.perf_counter() - start, 3)
    result["sample_rate"] = getattr(model, "sr", None)

    if not args.reference:
        result["generation_status"] = "PENDING_REFERENCE_AUDIO"
        print(json.dumps(result, indent=2))
        return 0

    metrics = generate_audio(
        Path(args.reference),
        DEFAULT_TEXT,
        Path(args.output),
        overwrite=True,
        model=model,
    )
    ffprobe(Path(args.output))
    result.update(metrics)
    result["generation_status"] = "PASS"
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
