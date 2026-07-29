#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

MOOD_PRESETS = {
    "warm": {
        "chord": [130.81, 164.81, 196.00, 261.63],
        "chord_vols": [0.14, 0.11, 0.09, 0.07],
        "tremolo_rate": 0.12,
        "accents": [(1046.50, 6.0, 0.9, 0.07), (1318.51, 12.5, 0.7, 0.06)],
        "master_vol": 7.2,
    },
    "story": {
        "chord": [110.00, 138.59, 164.81, 220.00],
        "chord_vols": [0.13, 0.10, 0.08, 0.06],
        "tremolo_rate": 0.1,
        "accents": [],
        "master_vol": 6.4,
    },
    "calm": {
        "chord": [130.81, 164.81, 196.00, 261.63],
        "chord_vols": [0.12, 0.10, 0.08, 0.06],
        "tremolo_rate": 0.10,
        "accents": [(392.00, 5.0, 0.5, 0.05), (493.88, 5.4, 0.5, 0.05), (587.33, 5.8, 0.6, 0.05)],
        "master_vol": 6.8,
    },
    "energetic": {
        "chord": [146.83, 185.00, 220.00, 293.66],
        "chord_vols": [0.13, 0.11, 0.09, 0.07],
        "tremolo_rate": 0.18,
        "accents": [(1174.66, 3.5, 0.6, 0.08), (1479.98, 7.0, 0.5, 0.07), (1174.66, 10.5, 0.6, 0.08)],
        "master_vol": 8.0,
    },
}


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def render_ambient_bed(mood: str, duration: float, output: Path) -> None:
    preset = MOOD_PRESETS.get(mood, MOOD_PRESETS["warm"])
    chord = preset["chord"]
    chord_vols = preset["chord_vols"]
    accents = preset["accents"]

    inputs: list[str] = []
    for freq in chord:
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration:.3f}"]
    for freq, _start, dur, _vol in accents:
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={dur:.3f}"]

    filters = []
    chord_labels = []
    for index, vol in enumerate(chord_vols):
        filters.append(f"[{index}:a]volume={vol}[c{index}]")
        chord_labels.append(f"[c{index}]")
    filters.append(
        "".join(chord_labels) + f"amix=inputs={len(chord)}:duration=longest:normalize=0,"
        f"tremolo=f={preset['tremolo_rate']}:d=0.3[pad]"
    )

    accent_labels = []
    for i, (_freq, start, dur, vol) in enumerate(accents):
        idx = len(chord) + i
        delay_ms = int(start * 1000)
        fade_start = max(dur - 0.05, 0.05)
        filters.append(
            f"[{idx}:a]afade=t=out:st=0.05:d={fade_start:.2f},volume={vol},"
            f"adelay={delay_ms}|{delay_ms}[acc{i}]"
        )
        accent_labels.append(f"[acc{i}]")

    if accent_labels:
        mix_inputs = "[pad]" + "".join(accent_labels)
        filters.append(f"{mix_inputs}amix=inputs={1 + len(accent_labels)}:duration=longest:normalize=0[mix]")
        final = "mix"
    else:
        final = "pad"

    fade_out_start = max(duration - 2.5, 0.0)
    filters.append(
        f"[{final}]afade=t=in:st=0:d=2.0,afade=t=out:st={fade_out_start:.2f}:d=2.5,"
        f"volume={preset['master_vol']}[out]"
    )

    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[out]", "-ar", "44100", "-t", f"{duration:.3f}", str(output)]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def mix_music_into_reel(reel_path: Path, mood: str, music_volume: float, output: Path) -> None:
    duration = probe_duration(reel_path)
    music_path = output.parent / f"_{mood}_ambient_bed_tmp.wav"
    render_ambient_bed(mood, duration, music_path)

    cmd = [
        "ffmpeg", "-y", "-i", str(reel_path), "-i", str(music_path),
        "-filter_complex",
        # normalize=0 keeps the voice at its original level (no auto-attenuation from
        # summing two inputs), but that means voice+music can exceed 0dBFS at the
        # voice's own peaks regardless of how quiet the music is - alimiter catches
        # that without perceptibly changing the mix, instead of guessing at gain values.
        f"[1:a]volume={music_volume}[music];[0:a][music]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.85[aout]",
        "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-shortest", str(output),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    music_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mix a mood-matched ambient music bed into a finished reel.")
    parser.add_argument("reel", help="Path to an existing rendered reel.mp4")
    parser.add_argument("mood", choices=sorted(MOOD_PRESETS), help="Mood preset to generate")
    parser.add_argument("--volume", type=float, default=0.42, help="Relative music volume under the voice (subtle default)")
    parser.add_argument("--output", help="Output path (default: <reel>_with_music.mp4 next to the input)")
    args = parser.parse_args()

    reel_path = Path(args.reel).resolve()
    output = Path(args.output).resolve() if args.output else reel_path.with_name(reel_path.stem + "_with_music.mp4")
    try:
        mix_music_into_reel(reel_path, args.mood, args.volume, output)
    except subprocess.CalledProcessError as exc:
        print(f"ERROR: {exc.stderr or exc}", file=sys.stderr)
        return 1
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
