#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import quote

import cloud_video
import cloud_voice
from script_writer import ScriptWriterError, generate_script as _shared_generate_script

STUDIO_URL = os.environ.get('REEL_STUDIO_URL', 'http://127.0.0.1:7870')

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v'}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

# Chatterbox mispronounces the brand's stylized spelling ("Makerz", "Marvelz", the bare
# domain). This only rewrites what gets SPOKEN - captions/hashtags keep the real spelling
# and full URL/handle, since those are read as text, not heard.
_TTS_TEXT_SUBS = [
    (re.compile(r'www\.makerznmarvelz\.ca', re.IGNORECASE), 'Makers and Marvels dot C A'),
    (re.compile(r'makerznmarvelz\.ca', re.IGNORECASE), 'Makers and Marvels dot C A'),
    (re.compile(r'@makerz_and_marvelz', re.IGNORECASE), 'Makers and Marvels'),
    (re.compile(r'Makerz\s*(?:and|&)\s*Marvelz', re.IGNORECASE), 'Makers and Marvels'),
    (re.compile(r'\bMakerz\b', re.IGNORECASE), 'Makers'),
    (re.compile(r'\bMarvelz\b', re.IGNORECASE), 'Marvels'),
]


def phoneticize_for_tts(text: str) -> str:
    for pattern, replacement in _TTS_TEXT_SUBS:
        text = pattern.sub(replacement, text)
    return text


class JobError(RuntimeError):
    pass


def read_text(path: Path) -> str:
    return path.read_text(encoding='utf-8').strip() if path.exists() else ''


# WSL2's Windows<->Linux localhost port-forward occasionally hangs/drops under the
# sustained CPU load a long Chatterbox generation puts on the WSL side - this shows up
# as a bare TimeoutError (not always wrapped as URLError), so retry transient network
# faults a few times before giving up rather than losing an entire job to one hiccup.
_TRANSIENT_NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, OSError)
_MAX_NETWORK_RETRIES = 5


def http_json(method: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode('utf-8') if payload is not None else None
    last_exc: Exception | None = None
    for attempt in range(1, _MAX_NETWORK_RETRIES + 1):
        req = urllib.request.Request(f'{STUDIO_URL}{path}', data=data, method=method, headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except _TRANSIENT_NETWORK_ERRORS as exc:
            last_exc = exc
            if attempt < _MAX_NETWORK_RETRIES:
                print(f'  (network hiccup on {method} {path}, retry {attempt}/{_MAX_NETWORK_RETRIES}: {exc})')
                time.sleep(min(2 * attempt, 10))
    raise JobError(
        f'Could not reach Reel Studio at {STUDIO_URL} after {_MAX_NETWORK_RETRIES} attempts ({last_exc}). '
        'Start it first with start-reel-studio.ps1.'
    )


def build_multipart(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode('utf-8'))
    for field_name, path in files:
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        header = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; filename="{path.name}"\r\n'
            f'Content-Type: {mime}\r\n\r\n'
        ).encode('utf-8')
        parts.append(header + path.read_bytes() + b'\r\n')
    parts.append(f'--{boundary}--\r\n'.encode('utf-8'))
    return b''.join(parts), f'multipart/form-data; boundary={boundary}'


def http_multipart(path: str, fields: dict[str, str], files: list[tuple[str, Path]]) -> dict:
    body, content_type = build_multipart(fields, files)
    req = urllib.request.Request(f'{STUDIO_URL}{path}', data=body, method='POST', headers={'Content-Type': content_type})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.URLError as exc:
        raise JobError(f'Could not reach Reel Studio at {STUDIO_URL} ({exc}).') from exc


def download(path: str, dest: Path) -> None:
    last_exc: Exception | None = None
    for attempt in range(1, _MAX_NETWORK_RETRIES + 1):
        try:
            with urllib.request.urlopen(f'{STUDIO_URL}{path}', timeout=120) as resp:
                dest.write_bytes(resp.read())
            return
        except _TRANSIENT_NETWORK_ERRORS as exc:
            last_exc = exc
            if attempt < _MAX_NETWORK_RETRIES:
                print(f'  (network hiccup downloading {path}, retry {attempt}/{_MAX_NETWORK_RETRIES}: {exc})')
                time.sleep(min(2 * attempt, 10))
    raise JobError(f'Could not download {path} after {_MAX_NETWORK_RETRIES} attempts ({last_exc}).')


def wait_for_job(job_id: str, label: str) -> dict:
    while True:
        job = http_json('GET', f'/api/jobs/{job_id}')
        print(f'  [{label}] {job.get("status")}: {job.get("stage", "")}')
        if job.get('status') == 'complete':
            return job
        if job.get('status') == 'error':
            raise JobError(f'{label} failed: {job.get("error")}')
        time.sleep(2)


def generate_script(
    brief: str, mood: str, api_key: str | None, draft_model: str | None, reviewer_model: str | None
) -> tuple[str, list[str], str]:
    try:
        return _shared_generate_script(brief, mood, api_key, draft_model, reviewer_model)
    except ScriptWriterError as exc:
        raise JobError(str(exc)) from exc


def collect_media(job_dir: Path) -> list[Path]:
    media_dir = job_dir / 'images'
    if not media_dir.exists():
        media_dir = job_dir
    files = sorted(p for p in media_dir.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_EXTENSIONS)
    if not files:
        raise JobError(f'No product photos/clips found in {media_dir}')
    return files


def run_job(job_dir: Path, draft_model: str | None, reviewer_model: str | None) -> Path:
    job_dir = job_dir.resolve()
    if not job_dir.exists():
        raise JobError(f'Job folder not found: {job_dir}')

    brief = read_text(job_dir / 'brief.txt') or job_dir.name.replace('_', ' ')
    mood = read_text(job_dir / 'mood.txt') or 'warm'
    reference = read_text(job_dir / 'reference.txt')
    if not reference:
        raise JobError(
            'Add reference.txt with the exact voice reference filename from input/, '
            'e.g. "YourName - Warm Introduction.m4a"'
        )
    script = read_text(job_dir / 'script.txt')
    config = json.loads((job_dir / 'config.json').read_text(encoding='utf-8')) if (job_dir / 'config.json').exists() else {}

    api_key = os.environ.get('OPENROUTER_API_KEY')
    used_model = 'manual script.txt'
    hashtags = FALLBACK_HASHTAGS
    if not script:
        script, hashtags, used_model = generate_script(brief, mood, api_key, draft_model, reviewer_model)
    print(f'Script ({used_model}):\n  {script}\n')

    repo_root = job_dir.parents[1]
    voice_engine = config.get('voice_engine', 'local')
    hero_engine = config.get('hero_engine', 'manual')

    if hero_engine == 'cloud':
        gemini_key = os.environ.get('GEMINI_API_KEY')
        if not gemini_key:
            raise JobError('hero_engine is "cloud" but GEMINI_API_KEY is not set')
        images_dir = job_dir / 'images'
        hero_source_name = config.get('hero_source_image')
        if hero_source_name:
            hero_source = images_dir / hero_source_name
        else:
            candidates = sorted(p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
            if not candidates:
                raise JobError('hero_engine is "cloud" but no source image found in images/ to animate')
            hero_source = candidates[0]
        hero_prompt = config.get('hero_prompt')
        if not hero_prompt:
            raise JobError('hero_engine is "cloud" but config.json has no "hero_prompt"')
        avatar_name = config.get('avatar_image')
        avatar_refs = [images_dir / avatar_name] if avatar_name else None
        hero_output = images_dir / '00_ai_hero.mp4'
        print(f'Generating AI hero clip from {hero_source.name} via Veo (this bills your Gemini API key)...')
        cloud_video.generate_hero_clip(
            gemini_key, hero_source, hero_prompt, hero_output,
            duration_seconds=config.get('hero_duration', 6),
            reference_image_paths=avatar_refs,
        )
        print(f'Hero clip ready: {hero_output.name}')

    media_files = collect_media(job_dir)
    print(f'Media files: {[p.name for p in media_files]}')

    print('Generating voice...')
    if voice_engine == 'cloud':
        elevenlabs_key = os.environ.get('ELEVENLABS_API_KEY')
        if not elevenlabs_key:
            raise JobError('voice_engine is "cloud" but ELEVENLABS_API_KEY is not set')
        voice_name = config.get('elevenlabs_voice_name') or reference.split(' - ')[0]
        # ElevenLabs cloning improves with MORE reference audio in one clone (up to 25
        # files), unlike Chatterbox's per-clip conditioning - so gather every "Owner -
        # Mood.ext" clip for this owner into one robust clone instead of one clip per mood.
        # Delivery still varies per mood via voice_settings in generate_speech(), not via
        # separate clones.
        input_dir = repo_root / 'input'
        owner_clips = sorted(
            p for p in input_dir.iterdir()
            if p.is_file() and p.suffix.lower() in ('.wav', '.mp3', '.m4a')
            and p.stem.split(' - ', 1)[0].strip().lower() == voice_name.strip().lower()
        )
        if not owner_clips:
            raise JobError(f'No reference clips found in input/ for "{voice_name}"')
        cache_file = input_dir / '.elevenlabs_voice_ids.json'
        voice_id = cloud_voice.get_or_create_voice_id(elevenlabs_key, voice_name, owner_clips, cache_file)
        voice_output_path = repo_root / 'output' / f'{job_dir.name}_elevenlabs.mp3'
        voice_output_path.parent.mkdir(parents=True, exist_ok=True)
        cloud_voice.generate_speech(
            elevenlabs_key, voice_id, phoneticize_for_tts(script), voice_output_path,
            mood=config.get('mood_preset', 'neutral'),
        )
        voice_track_name = voice_output_path.name
        print(f'Cloud voice ready: {voice_track_name} (cloned from {len(owner_clips)} reference clips)')
    else:
        gen = http_json('POST', '/api/generate', {
            'reference': reference,
            'text': phoneticize_for_tts(script),
            'mood': config.get('mood_preset', 'neutral'),
            'exaggeration': config.get('exaggeration', 0.5),
            'cfg_weight': config.get('cfg_weight', 0.5),
            'output_name': job_dir.name,
        })
        voice_job = wait_for_job(gen['job_id'], 'voice')
        voice_track_name = voice_job['output']

    print('Rendering reel...')
    render = http_multipart(
        '/api/render-reel',
        {
            'voice_track': voice_track_name,
            'product_brief': brief,
            'script': script,
            'template': config.get('template', 'product_launch'),
            'caption_style': config.get('caption_style', 'clean'),
            'caption_position': config.get('caption_position', 'lower-third'),
            'fps': str(config.get('fps', 30)),
            'output_name': job_dir.name,
        },
        [('media_files', path) for path in media_files],
    )
    render_job = wait_for_job(render['job_id'], 'render')

    ready_dir = Path(os.environ.get('REEL_STUDIO_READY_DIR', job_dir.parents[1] / 'ready_to_post')) / job_dir.name
    ready_dir.mkdir(parents=True, exist_ok=True)
    download(f'/output/{quote(render_job["output"])}', ready_dir / 'reel.mp4')
    (ready_dir / 'caption.txt').write_text(script + '\n\n' + ' '.join(hashtags) + '\n', encoding='utf-8')
    return ready_dir


def main() -> int:
    parser = argparse.ArgumentParser(description='Batch-produce an Instagram reel from a job folder.')
    parser.add_argument('job', help='Path to a job folder (see jobs/_template for the expected layout)')
    parser.add_argument('--draft-model', help='OpenRouter model id to draft the script (default: first available free model)')
    parser.add_argument('--reviewer-model', help='OpenRouter model id to polish the draft (paid model, optional)')
    args = parser.parse_args()
    try:
        ready_dir = run_job(Path(args.job), args.draft_model, args.reviewer_model)
    except JobError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    print(f'Ready to post: {ready_dir / "reel.mp4"}')
    print(f'Caption/hashtags: {ready_dir / "caption.txt"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
