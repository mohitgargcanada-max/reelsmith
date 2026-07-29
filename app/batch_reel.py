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

STUDIO_URL = os.environ.get('REEL_STUDIO_URL', 'http://127.0.0.1:7870')
OPENROUTER_MODELS_URL = 'https://openrouter.ai/api/v1/models'
OPENROUTER_CHAT_URL = 'https://openrouter.ai/api/v1/chat/completions'
MAX_SCRIPT_CHARS = 420

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v'}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

FALLBACK_HASHTAGS = [
    '#HomeDecor', '#CandleLove', '#HandmadeCanada', '#BramptonBusiness',
    '#SoyCandles', '#SpiritualDecor', '#GTASmallBusiness', '#GiftIdeas',
    '#PoojaEssentials', '#MindfulLiving',
]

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


def openrouter_headers(api_key: str) -> dict:
    return {'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}'}


def pick_free_model(api_key: str) -> str:
    req = urllib.request.Request(OPENROUTER_MODELS_URL, headers=openrouter_headers(api_key))
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
    free_ids = sorted(item['id'] for item in payload.get('data', []) if item.get('id', '').endswith(':free'))
    if not free_ids:
        raise JobError('No free OpenRouter models available right now; pass --draft-model explicitly.')
    return free_ids[0]


def call_openrouter(api_key: str, model: str, system: str, prompt: str, max_tokens: int = 220) -> str:
    body = {
        'model': model,
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
        'temperature': 0.8,
        'max_tokens': max_tokens,
    }
    req = urllib.request.Request(
        OPENROUTER_CHAT_URL, data=json.dumps(body).encode('utf-8'), headers=openrouter_headers(api_key), method='POST'
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
    return payload['choices'][0]['message']['content'].strip()


def parse_script_response(raw: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(raw)
        script = re.sub(r'\s+', ' ', str(data.get('script', ''))).strip()
        hashtags = [str(tag) for tag in data.get('hashtags', []) if str(tag).strip()]
        if script:
            return script[:MAX_SCRIPT_CHARS], hashtags[:12]
    except (json.JSONDecodeError, AttributeError, TypeError):
        pass
    return re.sub(r'\s+', ' ', raw).strip()[:MAX_SCRIPT_CHARS], []


def generate_script(
    brief: str, mood: str, api_key: str | None, draft_model: str | None, reviewer_model: str | None
) -> tuple[str, list[str], str]:
    if not api_key:
        raise JobError('No script.txt in the job folder and OPENROUTER_API_KEY is not set - add one or the other.')
    model = draft_model or pick_free_model(api_key)
    prompt = (
        'Write a short Instagram Reel voiceover script for a handmade home-decor/candle brand.\n'
        f'Mood: {mood}\nProduct brief: {brief}\n'
        f'Max {MAX_SCRIPT_CHARS} characters of narration. Emotionally warm and sensory, ends with a soft call '
        'to action (visit the site, book an appointment, or place an order).\n'
        'Reply with ONLY JSON: {"script": "...", "hashtags": ["#tag1", "#tag2", ...]} with 8-12 relevant hashtags.'
    )
    draft_raw = call_openrouter(
        api_key, model,
        'You write concise, emotionally resonant short-form voiceover scripts for a small handmade-goods brand.',
        prompt,
    )
    script, hashtags = parse_script_response(draft_raw)
    used_model = model
    if reviewer_model:
        review_prompt = (
            'Tighten and elevate this Instagram Reel voiceover script for maximum emotional pull and a stronger '
            f'call to action, keeping it under {MAX_SCRIPT_CHARS} characters. Keep the same product facts.\n'
            f'Original brief: {brief}\nMood: {mood}\nDraft script: {script}\nDraft hashtags: {hashtags}\n'
            'Reply with ONLY JSON: {"script": "...", "hashtags": [...]}.'
        )
        review_raw = call_openrouter(
            api_key, reviewer_model,
            'You are a senior direct-response copywriter reviewing and polishing short-form voiceover scripts.',
            review_prompt,
        )
        reviewed_script, reviewed_hashtags = parse_script_response(review_raw)
        if reviewed_script:
            script, hashtags = reviewed_script, (reviewed_hashtags or hashtags)
        used_model = f'{model} -> reviewed by {reviewer_model}'
    return script, (hashtags or FALLBACK_HASHTAGS), used_model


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

    media_files = collect_media(job_dir)
    print(f'Media files: {[p.name for p in media_files]}')

    print('Generating voice...')
    gen = http_json('POST', '/api/generate', {
        'reference': reference,
        'text': phoneticize_for_tts(script),
        'mood': config.get('mood_preset', 'neutral'),
        'exaggeration': config.get('exaggeration', 0.5),
        'cfg_weight': config.get('cfg_weight', 0.5),
        'output_name': job_dir.name,
    })
    voice_job = wait_for_job(gen['job_id'], 'voice')

    print('Rendering reel...')
    render = http_multipart(
        '/api/render-reel',
        {
            'voice_track': voice_job['output'],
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
