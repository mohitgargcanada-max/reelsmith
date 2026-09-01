#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def render_sparkle_track(duration: float, output: Path) -> None:
    # Temporal noise mode regenerates random specks every frame on its own - no need to
    # scroll through a pre-rendered canvas. Generating at a small size then upscaling with
    # nearest-neighbor keeps this fast (~1s of render time per second of output) instead of
    # the ~30s/second a full-resolution geq-based approach cost in testing.
    cmd = [
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=black:s=270x480:d={duration:.3f}:r=30",
        "-vf",
        "noise=alls=60:allf=t,lutyuv=y='if(gt(val,235),255,0)':u=128:v=128,"
        "scale=1080:1920:flags=neighbor,gblur=sigma=4",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(output),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def add_sparkle_overlay(reel_path: Path, opacity: float, output: Path) -> None:
    duration = probe_duration(reel_path)
    sparkle_path = output.parent / "_sparkle_overlay_tmp.mp4"
    render_sparkle_track(duration, sparkle_path)

    cmd = [
        "ffmpeg", "-y", "-i", str(reel_path), "-i", str(sparkle_path),
        "-filter_complex",
        # blend defaults to processing in the input pixel format, and mixing the base
        # (yuv420p, limited range) with the sparkle track produced a strong purple/magenta
        # cast across the WHOLE frame, not just the sparkle dots - forcing both to gbrp
        # (planar RGB) before blending, then back to yuv420p after, fixed it. Verified
        # against a pure-black-background sparkle track (confirmed YMIN=0) - this was a
        # colorspace mismatch in the blend step itself, not a black-level problem upstream.
        f"[0:v]format=gbrp[base];[1:v]format=gbrp[spk];"
        f"[base][spk]blend=all_mode=screen:all_opacity={opacity},format=yuv420p[vout]",
        "-map", "[vout]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-c:a", "copy", "-shortest", str(output),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    sparkle_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Add a soft floating-light sparkle overlay to a finished reel.")
    parser.add_argument("reel", help="Path to an existing rendered reel.mp4 (or reel_with_music.mp4)")
    parser.add_argument("--opacity", type=float, default=0.5, help="Screen-blend opacity for the sparkle layer")
    parser.add_argument("--output", help="Output path (default: <reel>_sparkle.mp4 next to the input)")
    args = parser.parse_args()

    reel_path = Path(args.reel).resolve()
    output = Path(args.output).resolve() if args.output else reel_path.with_name(reel_path.stem + "_sparkle.mp4")
    try:
        add_sparkle_overlay(reel_path, args.opacity, output)
    except subprocess.CalledProcessError as exc:
        print(f"ERROR: {exc.stderr or exc}", file=sys.stderr)
        return 1
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
