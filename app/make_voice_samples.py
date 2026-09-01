#!/usr/bin/env python3
import json
import subprocess
import time
from pathlib import Path

from clone_voice_chatterbox import INPUT_DIR, OUTPUT_DIR, generate_audio, load_model
from web_app import suggest_script, tuning_for

RUN_ID = time.strftime("%Y%m%d-%H%M%S")
RUN_DIR = OUTPUT_DIR / f"samples-{RUN_ID}"
MANIFEST = RUN_DIR / "manifest.json"

SAMPLES = [
    ("Rachna - Call to action tone.m4a", "5 sec", "Call to action"),
    ("Rachna - Premium Luxury Tone.m4a", "5 sec", "Product"),
    ("Rachna - Soft emotional Tone.m4a", "5 sec", "Story"),
    ("Rachna - Excited Tone.m4a", "5 sec", "Intro"),
]


def run(cmd):
    subprocess.run(cmd, check=True, text=True)


def write_manifest(items):
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(items, indent=2), encoding="utf-8")


def concat_with_pauses(paths, output):
    concat_file = RUN_DIR / "concat.txt"
    silence = RUN_DIR / "pause-450ms.wav"
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
        "-t", "0.45", "-sample_fmt", "s16", str(silence),
    ])
    lines = []
    for index, path in enumerate(paths):
        lines.append(f"file '{path}'")
        if index != len(paths) - 1:
            lines.append(f"file '{silence}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", str(output),
    ])


def main():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    write_manifest(items)
    model = load_model()
    outputs = []
    for index, (filename, duration, purpose) in enumerate(SAMPLES, start=1):
        mood = Path(filename).stem.replace("Rachna - ", "")
        expression, stability, seed = tuning_for(mood)
        text = suggest_script("custom", mood, duration, purpose)
        output = RUN_DIR / f"{index:02d}-{mood.replace(' ', '-')}.wav"
        item = {
            "index": index,
            "reference": str(INPUT_DIR / filename),
            "mood": mood,
            "duration": duration,
            "purpose": purpose,
            "expression": expression,
            "stability": stability,
            "seed": seed,
            "text": text,
            "output": str(output),
            "status": "running",
        }
        items.append(item)
        write_manifest(items)
        try:
            item["metrics"] = generate_audio(
                reference=INPUT_DIR / filename,
                text=text,
                output=output,
                overwrite=True,
                exaggeration=expression,
                cfg_weight=stability,
                seed=seed,
                model=model,
            )
            item["status"] = "done"
            outputs.append(output)
        except Exception as exc:
            item["status"] = "failed"
            item["error"] = str(exc)
            write_manifest(items)
            raise
        write_manifest(items)
    final = RUN_DIR / "Rachna-combined-demo.wav"
    concat_with_pauses(outputs, final)
    items.append({"status": "combined", "output": str(final), "clip_count": len(outputs)})
    write_manifest(items)
    print(str(MANIFEST))


if __name__ == "__main__":
    main()
