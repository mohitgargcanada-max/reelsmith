#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "veo-3.1-lite-generate-preview"


def _crop_to_9x16(source: Path, dest: Path) -> None:
    # Veo preserves the SOURCE image's aspect ratio inside the output canvas rather than
    # filling it - a non-9:16 reference photo produces a letterboxed (black-bar) result,
    # confirmed by testing (bars present from frame 1, not a transition artifact). Pre-crop
    # to exact 9:16 so Veo has nothing to letterbox.
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(source), "-vf",
         "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
         "-frames:v", "1", str(dest)],
        check=True, capture_output=True, text=True,
    )


class CloudVideoError(RuntimeError):
    pass


_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _request(api_key: str, method: str, url: str, body: dict | None = None, max_retries: int = 4) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    last_detail = ""
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(
            url, data=data, method=method,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            # Transient backend errors (Google-side overload, not our request) - same class
            # of flakiness we hit and fixed with retries in batch_reel.py's network calls.
            # 400s (our request being wrong) are NOT retried - those need a code fix, not a retry.
            if exc.code not in _RETRYABLE_STATUS or attempt == max_retries:
                raise CloudVideoError(f"Veo API error {exc.code}: {detail}") from exc
            last_detail = detail
            print(f"  (transient Veo API error {exc.code}, retry {attempt}/{max_retries}: {last_detail[:120]})")
            time.sleep(min(5 * attempt, 20))
    raise CloudVideoError(f"Veo API failed after {max_retries} attempts: {last_detail}")


def generate_hero_clip(
    api_key: str,
    image_path: Path | None,
    prompt: str,
    output: Path,
    duration_seconds: int = 6,
    aspect_ratio: str = "9:16",
    resolution: str = "1080p",
    reference_image_paths: list[Path] | None = None,
    model: str = DEFAULT_MODEL,
    poll_interval: float = 10.0,
    timeout: float = 600.0,
) -> None:
    # image_path anchors the literal starting frame (classic image-to-video: animate THIS
    # photo). Neither image_path nor reference_image_paths is required - omitting both is a
    # plain text-to-video call. NOTE: referenceImages returned a 400 ("isn't supported by
    # this model") on veo-3.1-lite-generate-preview - confirmed by an actual failed call.
    # That multi-image "concept + our product" combo needs veo-3.1-generate-preview or
    # -fast-generate-preview instead, at their higher per-second cost.
    with tempfile.TemporaryDirectory(prefix="veo-crop-") as tmp:
        tmp_dir = Path(tmp)
        instance: dict = {"prompt": prompt}
        if image_path is not None:
            cropped_source = tmp_dir / "source.jpg"
            _crop_to_9x16(image_path, cropped_source)
            image_b64 = base64.b64encode(cropped_source.read_bytes()).decode("ascii")
            # Veo's predictLongRunning endpoint rejects the Gemini-text-API-style "inlineData"
            # wrapper with a 400 ("isn't supported by this model") - confirmed by an actual
            # failed call. It wants bytesBase64Encoded directly on the image object instead.
            instance["image"] = {"bytesBase64Encoded": image_b64, "mimeType": "image/jpeg"}
        # Best-effort: lets an avatar/character photo ride alongside the product shot for
        # likeness consistency, mirroring Flow's "Ingredients to Video". Less thoroughly
        # documented than single-image conditioning - verify output quality before relying on it.
        if reference_image_paths:
            reference_entries = []
            for index, p in enumerate(reference_image_paths):
                cropped_ref = tmp_dir / f"ref_{index}.jpg"
                _crop_to_9x16(p, cropped_ref)
                reference_entries.append({
                    "image": {
                        "bytesBase64Encoded": base64.b64encode(cropped_ref.read_bytes()).decode("ascii"),
                        "mimeType": "image/jpeg",
                    }
                })
            instance["referenceImages"] = reference_entries

    body = {
        "instances": [instance],
        "parameters": {
            "aspectRatio": aspect_ratio,
            "durationSeconds": duration_seconds,
            "resolution": resolution,
            "personGeneration": "allow_all",
        },
    }

    started = _request(api_key, "POST", f"{BASE_URL}/models/{model}:predictLongRunning", body)
    operation_name = started.get("name")
    if not operation_name:
        raise CloudVideoError(f"No operation name in response: {started}")

    deadline = time.monotonic() + timeout
    while True:
        status = _request(api_key, "GET", f"{BASE_URL}/{operation_name}")
        if status.get("done"):
            break
        if time.monotonic() > deadline:
            raise CloudVideoError(f"Timed out waiting for Veo operation {operation_name}")
        time.sleep(poll_interval)

    if "error" in status:
        raise CloudVideoError(f"Veo generation failed: {status['error']}")

    try:
        video_uri = status["response"]["generateVideoResponse"]["generatedSamples"][0]["video"]["uri"]
    except (KeyError, IndexError) as exc:
        raise CloudVideoError(f"Unexpected Veo response shape: {status}") from exc

    req = urllib.request.Request(video_uri, headers={"x-goog-api-key": api_key})
    with urllib.request.urlopen(req, timeout=120) as resp:
        output.write_bytes(resp.read())


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate an AI hero clip from a product photo via Veo.")
    parser.add_argument("image", help="Path to the reference product photo")
    parser.add_argument("prompt", help="Description of the desired motion/scene")
    parser.add_argument("output", help="Where to write the resulting MP4")
    parser.add_argument("--duration", type=int, default=6)
    parser.add_argument("--aspect-ratio", default="9:16")
    parser.add_argument("--resolution", default="1080p")
    parser.add_argument("--avatar-image", help="Optional second reference image (e.g. a person) for likeness")
    parser.add_argument(
        "--concept-mode", action="store_true",
        help="Treat 'image' as a reference asset instead of the anchor frame, so Veo builds "
             "the scene from the prompt/concept rather than animating the literal photo",
    )
    parser.add_argument("--api-key", help="Defaults to $GEMINI_API_KEY")
    args = parser.parse_args()

    import os
    api_key = args.api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: set GEMINI_API_KEY or pass --api-key", file=sys.stderr)
        return 1

    avatar_ref = [Path(args.avatar_image)] if args.avatar_image else []
    if args.concept_mode:
        anchor_image = None
        refs = [Path(args.image), *avatar_ref]
    else:
        anchor_image = Path(args.image)
        refs = avatar_ref or None
    try:
        generate_hero_clip(
            api_key, anchor_image, args.prompt, Path(args.output),
            duration_seconds=args.duration, aspect_ratio=args.aspect_ratio,
            resolution=args.resolution, reference_image_paths=refs,
        )
    except CloudVideoError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
