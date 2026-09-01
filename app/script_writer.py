#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

OPENROUTER_MODELS_URL = 'https://openrouter.ai/api/v1/models'
OPENROUTER_CHAT_URL = 'https://openrouter.ai/api/v1/chat/completions'
MAX_SCRIPT_CHARS = 420

FALLBACK_HASHTAGS = [
    '#HomeDecor', '#CandleLove', '#HandmadeCanada', '#BramptonBusiness',
    '#SoyCandles', '#SpiritualDecor', '#GTASmallBusiness', '#GiftIdeas',
    '#PoojaEssentials', '#MindfulLiving',
]


class ScriptWriterError(RuntimeError):
    pass


def openrouter_headers(api_key: str) -> dict:
    return {'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}'}


def pick_free_model(api_key: str) -> str:
    req = urllib.request.Request(OPENROUTER_MODELS_URL, headers=openrouter_headers(api_key))
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace')[:300]
        raise ScriptWriterError(f'OpenRouter model list failed ({exc.code}): {detail}') from exc
    free_ids = sorted(item['id'] for item in payload.get('data', []) if item.get('id', '').endswith(':free'))
    if not free_ids:
        raise ScriptWriterError('No free OpenRouter models available right now; pick one explicitly.')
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
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace')[:300]
        raise ScriptWriterError(f'OpenRouter request failed ({exc.code}): {detail}') from exc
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
        raise ScriptWriterError('OPENROUTER_API_KEY is not set - add one, or write the script by hand.')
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
