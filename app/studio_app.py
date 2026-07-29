#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from clone_voice_chatterbox import (
    AppError,
    INPUT_DIR,
    MAX_TEXT_CHARS,
    OUTPUT_DIR,
    duration_seconds,
    generate_audio,
    load_model,
    setup_logging,
)

ROOT = Path(os.environ.get('VOICE_CLONING_ROOT', '/mnt/c/Users/Mohit/cloning'))
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / 'studio_static'
CHUNK_CACHE_DIR = OUTPUT_DIR / 'chunk_cache'
RENDER_DIR = ROOT / 'render_jobs'
AUDIO_EXTENSIONS = {'.wav', '.mp3', '.m4a'}
VIDEO_EXTENSIONS = {'.mp4'}
MEDIA_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov', '.m4v'}
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
OUTPUT_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS

app = FastAPI(title='Local Reel Studio', version='0.1.0')
app.mount('/static', StaticFiles(directory=str(STATIC_DIR)), name='static')

_MODEL: Any | None = None
_MODEL_LOCK = threading.Lock()
_JOB_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}

MOOD_PRESETS = [
    {
        'id': 'neutral',
        'label': 'Neutral clone',
        'line': 'Balanced delivery for general narration.',
        'script': 'Our handcrafted soy candles combine luxury ingredients with high-quality glass jars for a modern, elegant glow.',
        'exaggeration': 0.50,
        'cfg_weight': 0.50,
        'pacing': 48,
        'warmth': 55,
        'energy': 42,
        'clarity': 76,
    },
    {
        'id': 'warm',
        'label': 'Warm and trustworthy',
        'line': 'Soft personal delivery for explainers and testimonials.',
        'script': 'Bring home a softer glow with candles designed to feel calm, premium, and personal from the first light.',
        'exaggeration': 0.46,
        'cfg_weight': 0.42,
        'pacing': 38,
        'warmth': 84,
        'energy': 34,
        'clarity': 68,
    },
    {
        'id': 'energetic',
        'label': 'Energetic reel',
        'line': 'Brighter pacing for hooks, launches, and short social edits.',
        'script': 'Meet your new favorite candle: clean burn, elegant glass, and a fragrance that makes every corner feel alive.',
        'exaggeration': 0.74,
        'cfg_weight': 0.36,
        'pacing': 76,
        'warmth': 62,
        'energy': 86,
        'clarity': 70,
    },
    {
        'id': 'calm',
        'label': 'Calm explainer',
        'line': 'Steady tone for tutorials, walkthroughs, and educational narration.',
        'script': 'Each candle is poured with care, blended for a clean burn, and finished in glass that belongs in a beautiful home.',
        'exaggeration': 0.40,
        'cfg_weight': 0.58,
        'pacing': 30,
        'warmth': 72,
        'energy': 24,
        'clarity': 82,
    },
    {
        'id': 'story',
        'label': 'Storytelling',
        'line': 'More expressive phrasing for narrative and emotional scripts.',
        'script': 'There is a quiet kind of luxury in lighting a candle that feels handcrafted, intentional, and made for your space.',
        'exaggeration': 0.66,
        'cfg_weight': 0.44,
        'pacing': 54,
        'warmth': 78,
        'energy': 55,
        'clarity': 65,
    },
    {
        'id': 'urgent',
        'label': 'Urgent hook',
        'line': 'Sharper delivery for calls to action and deadline-driven posts.',
        'script': 'Your space deserves this glow. Choose your scent today and make every evening feel instantly more refined.',
        'exaggeration': 0.82,
        'cfg_weight': 0.34,
        'pacing': 88,
        'warmth': 48,
        'energy': 92,
        'clarity': 74,
    },
]

REEL_TEMPLATES = [
    {'id': 'product_launch', 'label': 'Product launch', 'beats': ['Hook', 'Texture', 'Benefit', 'Close']},
    {'id': 'testimonial', 'label': 'Founder voice', 'beats': ['Problem', 'Craft', 'Trust', 'Action']},
    {'id': 'story', 'label': 'Story reel', 'beats': ['Scene', 'Feeling', 'Detail', 'Reveal']},
    {'id': 'offer', 'label': 'Offer reel', 'beats': ['Need', 'Proof', 'Value', 'CTA']},
]


class GenerateRequest(BaseModel):
    reference: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    mood: str = 'neutral'
    custom_mood: str = ''
    exaggeration: float = Field(0.5, ge=0.25, le=2.0)
    cfg_weight: float = Field(0.5, ge=0.0, le=1.0)
    seed: int | None = None
    output_name: str = ''
    allow_long: bool = True
    draft: bool = False


class ReelPlanRequest(BaseModel):
    voice_track: str = ''
    media_names: list[str] = []
    product_brief: str = ''
    template: str = 'product_launch'
    caption_style: str = 'clean'
    caption_position: str = 'lower-third'
    fps: int = 30
    output_name: str = 'reel_draft.mp4'


def safe_slug(value: str, fallback: str = 'studio_output') -> str:
    value = re.sub(r'[^A-Za-z0-9_. -]+', '', value or '').strip().replace(' ', '_')
    value = value.strip('._-')
    return value or fallback


def audio_files(directory: Path, extensions: set[str]) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(
        [path for path in directory.iterdir() if path.is_file() and path.suffix.lower() in extensions],
        key=lambda p: p.name.lower(),
    )


def voice_owner(filename: str) -> str:
    stem = Path(filename).stem
    if ' - ' in stem:
        return stem.split(' - ', 1)[0].strip() or 'Unassigned'
    if '_' in stem:
        first = stem.split('_', 1)[0].strip()
        if first:
            return first
    return 'Unassigned'


def mood_from_reference(filename: str) -> str:
    stem = Path(filename).stem
    if ' - ' in stem:
        return stem.split(' - ', 1)[1].strip()
    parts = re.split(r'[_-]+', stem)
    return ' '.join(parts[1:]).strip() if len(parts) > 1 else 'Neutral'


def list_references() -> list[dict[str, Any]]:
    items = []
    for path in audio_files(INPUT_DIR, AUDIO_EXTENSIONS):
        owner = voice_owner(path.name)
        mood = mood_from_reference(path.name)
        items.append({
            'filename': path.name,
            'label': f'{owner} - {mood}',
            'owner': owner,
            'mood': mood,
            'size_mb': round(path.stat().st_size / (1024 * 1024), 2),
        })
    return items


def list_outputs() -> list[dict[str, Any]]:
    items = []
    for path in audio_files(OUTPUT_DIR, AUDIO_EXTENSIONS):
        try:
            dur = round(duration_seconds(path), 2)
        except Exception:
            dur = None
        items.append({
            'filename': path.name,
            'label': path.name,
            'duration_seconds': dur,
            'size_mb': round(path.stat().st_size / (1024 * 1024), 2),
            'url': f'/output/{quote(path.name)}',
        })
    return sorted(items, key=lambda item: item['filename'].lower(), reverse=True)


def list_reels() -> list[dict[str, Any]]:
    items = []
    for path in audio_files(OUTPUT_DIR, VIDEO_EXTENSIONS):
        items.append({
            'filename': path.name,
            'label': path.name,
            'size_mb': round(path.stat().st_size / (1024 * 1024), 2),
            'url': f'/output/{quote(path.name)}',
        })
    return sorted(items, key=lambda item: item['filename'].lower(), reverse=True)


def resolve_under(base: Path, value: str) -> Path:
    candidate = (base / value).resolve()
    root = base.resolve()
    if candidate != root and root not in candidate.parents:
        raise HTTPException(status_code=400, detail='Invalid path')
    return candidate


def resolve_reference(value: str) -> Path:
    path = resolve_under(INPUT_DIR, value)
    if not path.exists() or path.suffix.lower() not in AUDIO_EXTENSIONS:
        raise HTTPException(status_code=404, detail=f'Reference audio not found: {value}')
    return path


def resolve_output_audio(value: str) -> Path:
    path = resolve_under(OUTPUT_DIR, value)
    if not path.exists() or path.suffix.lower() not in AUDIO_EXTENSIONS:
        raise HTTPException(status_code=404, detail=f'Generated voice track not found: {value}')
    return path


def get_model_cached():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            _MODEL = load_model()
        return _MODEL


def split_text(text: str, max_chars: int = MAX_TEXT_CHARS) -> list[str]:
    text = re.sub(r'\s+', ' ', text.strip())
    if not text:
        return []
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks: list[str] = []
    current = ''
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            words = sentence.split()
            for word in words:
                candidate = f'{current} {word}'.strip()
                if len(candidate) > max_chars and current:
                    chunks.append(current)
                    current = word
                else:
                    current = candidate
            continue
        candidate = f'{current} {sentence}'.strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def cache_path(reference: Path, text: str, mood: str, exaggeration: float, cfg_weight: float, seed: int | None) -> Path:
    ref_sig = f'{reference.name}:{reference.stat().st_size}:{int(reference.stat().st_mtime)}'
    payload = json.dumps({
        'ref': ref_sig,
        'text': text,
        'mood': mood,
        'exaggeration': round(exaggeration, 3),
        'cfg_weight': round(cfg_weight, 3),
        'seed': seed,
    }, sort_keys=True).encode('utf-8')
    return CHUNK_CACHE_DIR / f'{hashlib.sha256(payload).hexdigest()[:24]}.wav'


def make_lead_silence(reference: Path, duration_ms: int, output: Path) -> Path:
    with wave.open(str(reference), 'rb') as ref:
        params = ref.getparams()
    frame_count = int(params.framerate * duration_ms / 1000)
    with wave.open(str(output), 'wb') as silence:
        silence.setparams(params)
        silence.writeframes(b'\x00' * frame_count * params.sampwidth * params.nchannels)
    return output


def concat_wavs(paths: list[Path], output: Path) -> None:
    if not paths:
        raise AppError('No audio chunks were generated')
    output.parent.mkdir(parents=True, exist_ok=True)
    if len(paths) == 1:
        shutil.copyfile(paths[0], output)
        return
    with wave.open(str(paths[0]), 'rb') as first:
        params = first.getparams()
    with wave.open(str(output), 'wb') as target:
        target.setparams(params)
        for path in paths:
            with wave.open(str(path), 'rb') as source:
                if source.getparams()[:3] != params[:3]:
                    raise AppError('Generated chunks do not share the same WAV format')
                target.writeframes(source.readframes(source.getnframes()))


def media_filename(filename: str | None, index: int) -> str:
    source = Path(filename or f'media_{index:02d}')
    suffix = source.suffix.lower()
    if suffix not in MEDIA_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f'Unsupported media file type: {filename or "unknown"}')
    return f'{index:02d}_{safe_slug(source.stem, f"media_{index:02d}")}{suffix}'


def run_ffmpeg(cmd: list[str]) -> None:
    try:
        subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        raise AppError('FFmpeg is required for reel rendering but was not found') from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        raise AppError(f'FFmpeg failed: {detail[-1400:]}') from exc


def caption_text(script: str, product_brief: str) -> str:
    text = re.sub(r'\s+', ' ', (script or product_brief or '').strip())
    if not text:
        return 'Handcrafted with care.'
    first = re.split(r'(?<=[.!?])\s+', text)[0].strip()
    return first[:150].rstrip()


def wrap_caption_lines(text: str, caption_style: str) -> str:
    # drawtext doesn't auto-wrap - a full sentence at these font sizes is wider than
    # the 1080px frame and was rendering cut off at both edges. Wrap it ourselves.
    max_chars = 22 if caption_style == 'bold' else 28
    words = text.split()
    lines: list[str] = []
    current = ''
    for word in words:
        candidate = f'{current} {word}'.strip()
        if len(candidate) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return '\n'.join(lines)


def caption_filter(caption_file: Path, caption_style: str, caption_position: str) -> str:
    fontsize = 66 if caption_style == 'bold' else 54
    boxcolor = 'black@0.62' if caption_style != 'premium' else 'black@0.48'
    y_position = {
        'top-hook': '150',
        'center': '(h-text_h)/2',
        'lower-third': 'h-text_h-230',
    }.get(caption_position, 'h-text_h-230')
    return (
        'drawtext='
        f'textfile={caption_file.as_posix()}:'
        'fontcolor=white:'
        f'fontsize={fontsize}:'
        'line_spacing=8:'
        'box=1:'
        f'boxcolor={boxcolor}:'
        'boxborderw=24:'
        'x=(w-text_w)/2:'
        f'y={y_position}'
    )


def build_media_segment(source: Path, duration: float, fps: int, output: Path) -> None:
    if source.suffix.lower() in IMAGE_EXTENSIONS:
        # Ken Burns: scale to 2x target so the zoom has room to move, then let zoompan
        # do its own crop/zoom over an exact frame count. Mixing this with an outer -t
        # on a looped image conflicts with zoompan's own frame count and produces a
        # runaway-length render - verified by testing before wiring this in.
        frame_count = max(1, round(duration * fps))
        video_filter = (
            'scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,'
            f"zoompan=z='min(zoom+0.0012,1.15)':d={frame_count}:s=1080x1920:fps={fps}:"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)',setsar=1,format=yuv420p"
        )
        cmd = ['ffmpeg', '-y', '-loop', '1', '-i', str(source)]
        cmd += ['-vf', video_filter, '-frames:v', str(frame_count), '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', str(output)]
    else:
        video_filter = (
            'scale=1080:1920:force_original_aspect_ratio=increase,'
            'crop=1080:1920,setsar=1,'
            f'fps={fps},format=yuv420p'
        )
        cmd = ['ffmpeg', '-y', '-stream_loop', '-1', '-i', str(source), '-t', f'{duration:.3f}']
        cmd += ['-vf', video_filter, '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', str(output)]
    run_ffmpeg(cmd)


def concat_video_segments(segments: list[Path], output: Path) -> None:
    concat_file = output.with_suffix('.txt')
    concat_file.write_text('\n'.join(f"file '{path.as_posix()}'" for path in segments) + '\n', encoding='utf-8')
    run_ffmpeg(['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', str(concat_file), '-c', 'copy', str(output)])


def render_reel_video(
    media_paths: list[Path],
    audio_path: Path,
    output: Path,
    script: str,
    product_brief: str,
    caption_style: str,
    caption_position: str,
    fps: int,
    job_id: str,
) -> float:
    if not media_paths:
        raise AppError('Add at least one product photo or video before rendering')
    audio_duration = max(1.0, float(duration_seconds(audio_path)))
    scene_duration = max(2.5, audio_duration / max(1, len(media_paths)))
    asset_dir = output.parent / f'{output.stem}_assets'
    asset_dir.mkdir(parents=True, exist_ok=True)

    segments: list[Path] = [asset_dir / f'scene_{index:02d}.mp4' for index in range(1, len(media_paths) + 1)]
    set_job(job_id, stage=f'Rendering {len(media_paths)} scene(s) in parallel', progress=0.12)
    progress_lock = threading.Lock()
    completed = 0

    def render_one(index: int, media_path: Path, segment: Path) -> None:
        nonlocal completed
        build_media_segment(media_path, scene_duration, fps, segment)
        with progress_lock:
            completed += 1
            set_job(
                job_id,
                stage=f'Rendered scene {completed} of {len(media_paths)}',
                progress=round(0.12 + (completed / max(1, len(media_paths))) * 0.52, 3),
            )
            append_log(job_id, f'Scene {index}: {media_path.name}')

    # ffmpeg subprocesses are independent (no GIL contention), so this is real
    # parallelism across CPU cores rather than the sequential per-image loop before.
    workers = max(1, min(len(media_paths), os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(render_one, index, media_path, segments[index - 1])
            for index, media_path in enumerate(media_paths, start=1)
        ]
        for future in as_completed(futures):
            future.result()  # re-raise any AppError from a worker

    combined = asset_dir / 'visual_track.mp4'
    set_job(job_id, stage='Combining visual scenes', progress=0.72)
    concat_video_segments(segments, combined)

    caption_file = asset_dir / 'caption.txt'
    caption_file.write_text(wrap_caption_lines(caption_text(script, product_brief), caption_style), encoding='utf-8')
    set_job(job_id, stage='Mixing voice, captions, and video', progress=0.86)
    # Subtle bloom (split/blur/screen-blend at low opacity) composited with the caption
    # drawtext in one filter_complex pass over the whole combined track - cheaper and
    # lower-risk than per-scene effects, and tuned down after an early pass at 0.22
    # opacity washed the colors into a purple haze. 0.09 reads as a soft glow, not a filter.
    glow_and_caption = (
        '[0:v]split[base][blur_src];'
        '[blur_src]gblur=sigma=4[glow];'
        '[base][glow]blend=all_mode=screen:all_opacity=0.09[graded];'
        f"[graded]{caption_filter(caption_file, caption_style, caption_position)}[vout]"
    )
    run_ffmpeg([
        'ffmpeg', '-y',
        '-i', str(combined),
        '-i', str(audio_path),
        '-filter_complex', glow_and_caption,
        '-map', '[vout]',
        '-map', '1:a:0',
        '-t', f'{audio_duration:.3f}',
        '-shortest',
        '-c:v', 'libx264',
        '-preset', 'veryfast',
        '-crf', '22',
        '-c:a', 'aac',
        '-b:a', '160k',
        '-movflags', '+faststart',
        str(output),
    ])
    return round(audio_duration, 2)


def set_job(job_id: str, **updates: Any) -> dict[str, Any]:
    with _JOB_LOCK:
        job = JOBS.setdefault(job_id, {'id': job_id})
        job.update(updates)
        job['updated_at'] = datetime.utcnow().isoformat(timespec='seconds') + 'Z'
        return dict(job)


def append_log(job_id: str, message: str) -> None:
    with _JOB_LOCK:
        job = JOBS.setdefault(job_id, {'id': job_id})
        logs = job.setdefault('logs', [])
        logs.append(message)
        job['logs'] = logs[-12:]
        job['updated_at'] = datetime.utcnow().isoformat(timespec='seconds') + 'Z'


def run_generate_job(job_id: str, payload: GenerateRequest) -> None:
    started = time.perf_counter()
    try:
        reference = resolve_reference(payload.reference)
        chunks = split_text(payload.text)
        if not chunks:
            raise AppError('Narration text is required')
        if len(chunks) > 1 and not payload.allow_long and not payload.draft:
            raise AppError(f'Text needs {len(chunks)} chunks. Enable long narration to continue.')

        # Draft mode only renders the opening clip so she can hear voice/mood fit
        # in seconds instead of waiting on the full narration. Because it shares
        # the same content-hash cache as the full run, this first clip is reused
        # (not regenerated) if she then renders the full script unchanged.
        render_chunks = chunks[:1] if payload.draft else chunks

        mood_label = payload.custom_mood.strip() or payload.mood
        name_fallback = 'voice_draft' if payload.draft else 'voice_draft'
        output_slug = safe_slug(payload.output_name, name_fallback)
        if payload.draft and not output_slug.lower().endswith('_draft'):
            output_slug += '_draft'
        if not output_slug.lower().endswith('.wav'):
            output_slug += '.wav'
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output = OUTPUT_DIR / f'{Path(output_slug).stem}_{stamp}.wav'
        CHUNK_CACHE_DIR.mkdir(parents=True, exist_ok=True)

        set_job(
            job_id,
            status='running',
            stage='Preparing voice reference',
            progress=0.07,
            output=None,
            audio_url=None,
            chunk_count=len(render_chunks),
            draft=payload.draft,
        )
        append_log(job_id, f'Reference: {reference.name}')
        if payload.draft:
            append_log(job_id, f'Draft preview: rendering opening clip only (script has {len(chunks)} total)')
        else:
            append_log(job_id, f'Narration split into {len(chunks)} clip(s)')

        generated_paths: list[Path] = []
        model = get_model_cached()
        for index, chunk in enumerate(render_chunks, start=1):
            progress = 0.12 + ((index - 1) / max(1, len(render_chunks))) * 0.72
            set_job(job_id, stage=f'Generating clip {index} of {len(render_chunks)}', progress=round(progress, 3))
            chunk_output = cache_path(reference, chunk, mood_label, payload.exaggeration, payload.cfg_weight, payload.seed)
            if chunk_output.exists():
                append_log(job_id, f'Clip {index}: reused cached audio')
            else:
                append_log(job_id, f'Clip {index}: rendering {len(chunk)} characters')
                generate_audio(
                    reference=reference,
                    text=chunk,
                    output=chunk_output,
                    overwrite=True,
                    exaggeration=payload.exaggeration,
                    cfg_weight=payload.cfg_weight,
                    seed=payload.seed,
                    model=model,
                )
            generated_paths.append(chunk_output)

        # Chatterbox's onset on the very first generated chunk can clip or swallow the
        # opening word - a short true-silence lead-in gives it a beat before speech starts.
        if generated_paths:
            lead_silence = CHUNK_CACHE_DIR / '_lead_silence.wav'
            make_lead_silence(generated_paths[0], 200, lead_silence)
            generated_paths.insert(0, lead_silence)

        set_job(job_id, stage='Combining voice clips', progress=0.9)
        concat_wavs(generated_paths, output)
        dur = round(duration_seconds(output), 2)
        elapsed = round(time.perf_counter() - started, 2)
        append_log(job_id, f'Output: {output.name}')
        set_job(
            job_id,
            status='complete',
            stage='Voice ready',
            progress=1.0,
            output=output.name,
            audio_url=f'/output/{quote(output.name)}',
            duration_seconds=dur,
            elapsed_seconds=elapsed,
        )
    except Exception as exc:
        append_log(job_id, f'Error: {exc}')
        set_job(job_id, status='error', stage='Generation failed', progress=1.0, error=str(exc))


def run_render_job(
    job_id: str,
    voice_track: str,
    media_paths: list[Path],
    product_brief: str,
    script: str,
    caption_style: str,
    caption_position: str,
    fps: int,
    output_name: str,
) -> None:
    started = time.perf_counter()
    try:
        audio_path = resolve_output_audio(voice_track)
        output_slug = safe_slug(output_name, 'reel_draft.mp4')
        if not output_slug.lower().endswith('.mp4'):
            output_slug += '.mp4'
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output = OUTPUT_DIR / f'{Path(output_slug).stem}_{stamp}.mp4'

        set_job(job_id, status='running', stage='Preparing reel render', progress=0.06, output=None, video_url=None)
        append_log(job_id, f'Voice: {audio_path.name}')
        append_log(job_id, f'Media files: {len(media_paths)}')
        duration = render_reel_video(
            media_paths=media_paths,
            audio_path=audio_path,
            output=output,
            script=script,
            product_brief=product_brief,
            caption_style=caption_style,
            caption_position=caption_position,
            fps=max(24, min(60, fps)),
            job_id=job_id,
        )
        elapsed = round(time.perf_counter() - started, 2)
        append_log(job_id, f'Reel output: {output.name}')
        set_job(
            job_id,
            status='complete',
            stage='Reel ready',
            progress=1.0,
            output=output.name,
            video_url=f'/output/{quote(output.name)}',
            duration_seconds=duration,
            elapsed_seconds=elapsed,
        )
    except Exception as exc:
        append_log(job_id, f'Error: {exc}')
        set_job(job_id, status='error', stage='Render failed', progress=1.0, error=str(exc))


@app.get('/')
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / 'index.html')


@app.get('/api/bootstrap')
def bootstrap() -> dict[str, Any]:
    references = list_references()
    owners = sorted({item['owner'] for item in references})
    return {
        'references': references,
        'owners': owners,
        'outputs': list_outputs(),
        'reels': list_reels(),
        'moods': MOOD_PRESETS,
        'templates': REEL_TEMPLATES,
        'max_text_chars': MAX_TEXT_CHARS,
        'engine': {
            'name': 'Chatterbox CPU',
            'mode': 'local',
            'root': str(ROOT),
        },
    }


@app.get('/output/{filename:path}')
def output_file(filename: str) -> FileResponse:
    path = resolve_under(OUTPUT_DIR, filename)
    if not path.exists() or path.suffix.lower() not in OUTPUT_EXTENSIONS:
        raise HTTPException(status_code=404, detail='Output file not found')
    return FileResponse(path)


@app.post('/api/generate')
def start_generate(payload: GenerateRequest) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:12]
    set_job(
        job_id,
        status='queued',
        stage='Queued for CPU generation',
        progress=0,
        logs=['Job created'],
        created_at=datetime.utcnow().isoformat(timespec='seconds') + 'Z',
    )
    thread = threading.Thread(target=run_generate_job, args=(job_id, payload), daemon=True)
    thread.start()
    return {'job_id': job_id, 'job': JOBS[job_id]}


@app.post('/api/render-reel')
async def start_render_reel(
    voice_track: str = Form(...),
    product_brief: str = Form(''),
    script: str = Form(''),
    template: str = Form('product_launch'),
    caption_style: str = Form('clean'),
    caption_position: str = Form('lower-third'),
    fps: int = Form(30),
    output_name: str = Form('reel_draft.mp4'),
    media_files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    if not voice_track.strip():
        raise HTTPException(status_code=400, detail='Select or generate a voice track first')
    if not media_files:
        raise HTTPException(status_code=400, detail='Add at least one product photo or video')

    job_id = uuid.uuid4().hex[:12]
    media_dir = RENDER_DIR / job_id / 'media'
    media_dir.mkdir(parents=True, exist_ok=True)
    saved_media: list[Path] = []
    for index, upload in enumerate(media_files, start=1):
        filename = media_filename(upload.filename, index)
        target = media_dir / filename
        with target.open('wb') as handle:
            shutil.copyfileobj(upload.file, handle)
        saved_media.append(target)
        await upload.close()

    set_job(
        job_id,
        status='queued',
        stage='Queued for MP4 render',
        progress=0,
        logs=['Render job created'],
        created_at=datetime.utcnow().isoformat(timespec='seconds') + 'Z',
    )
    thread = threading.Thread(
        target=run_render_job,
        args=(job_id, voice_track, saved_media, product_brief, script, caption_style, caption_position, fps, output_name),
        daemon=True,
    )
    thread.start()
    return {'job_id': job_id, 'job': JOBS[job_id]}


@app.get('/api/jobs/{job_id}')
def get_job(job_id: str) -> dict[str, Any]:
    with _JOB_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail='Job not found')
        return dict(job)


@app.post('/api/reel-plan')
def reel_plan(payload: ReelPlanRequest) -> JSONResponse:
    template = next((item for item in REEL_TEMPLATES if item['id'] == payload.template), REEL_TEMPLATES[0])
    media_count = len([name for name in payload.media_names if name.strip()])
    warnings = []
    if not payload.voice_track:
        warnings.append('Select or generate a voice track before building the reel.')
    if media_count == 0:
        warnings.append('Add product photos or phone clips for the reel timeline.')
    if not payload.product_brief.strip():
        warnings.append('Add a product brief so captions and scene beats have direction.')

    seconds = max(12, min(60, media_count * 4 if media_count else 18))
    plan = {
        'format': '1080x1920 Instagram Reel',
        'duration_target_seconds': seconds,
        'template': template['label'],
        'beats': template['beats'],
        'media_count': media_count,
        'voice_track': payload.voice_track,
        'captions': f'{payload.caption_style} at {payload.caption_position}',
        'fps': payload.fps,
        'output_name': safe_slug(payload.output_name, 'reel_draft.mp4'),
        'warnings': warnings,
        'next_backend_step': 'Use Render MP4 to build the reel with FFmpeg.',
    }
    return JSONResponse(plan)


if __name__ == '__main__':
    import uvicorn

    setup_logging()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('REEL_STUDIO_PORT', '7870')), log_level='info')
