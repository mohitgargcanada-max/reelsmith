#!/usr/bin/env python3
import hashlib
import html
import json
import shutil
import subprocess
import sys
import re
import time
import traceback
import urllib.error
import urllib.request
import wave
from pathlib import Path

import gradio as gr

from clone_voice_chatterbox import INPUT_DIR, LOG_DIR, MAX_TEXT_CHARS, OUTPUT_DIR, generate_audio, load_model

LOG_DIR.mkdir(parents=True, exist_ok=True)
_log = open(LOG_DIR / "web_app_runtime.log", "a", buffering=1)
sys.stdout = _log
sys.stderr = _log

MODEL = None
MOOD_PRESETS = [
    "neutral",
    "warm",
    "calm",
    "soft",
    "happy",
    "excited",
    "confident",
    "sales",
    "storytelling",
    "luxury",
    "urgent",
    "custom",
]
AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a"}
DURATION_PRESETS = ["5 sec", "10 sec", "20 sec"]
PURPOSE_PRESETS = ["Intro", "Story", "Product", "Offer", "Call to action"]
OPENROUTER_DEFAULT_MODELS = [
    "openai/gpt-4o-mini",
    "google/gemini-2.5-flash",
    "anthropic/claude-3.5-haiku",
    "deepseek/deepseek-chat",
]
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
CHUNK_CACHE_DIR = OUTPUT_DIR / "_cache" / "chunks"
LONG_CHUNK_PRESETS = {
    "Short chunks": 80,
    "Medium chunks": 140,
    "Max CPU chunks": 210,
}

SCRIPT_TEMPLATES = {
    "Intro": {
        "5 sec": "Welcome in. Here is something thoughtful, beautiful, and made to feel personal.",
        "10 sec": "Welcome in. Today we are sharing something thoughtful, elegant, and made to feel personal from the very first moment.",
        "20 sec": "Welcome in. Some gifts are not just things you give. They carry a feeling, a memory, and a little piece of care. That is what makes them special.",
    },
    "Story": {
        "5 sec": "Every detail begins with care, and ends with a moment worth remembering.",
        "10 sec": "Every detail begins with care. From the first idea to the final finish, the goal is simple: make it meaningful.",
        "20 sec": "Every piece has a small story behind it. The colors, the finishing, and the little details come together to create something warm, useful, and memorable.",
    },
    "Product": {
        "5 sec": "This piece is crafted to look refined, feel useful, and leave an impression.",
        "10 sec": "This piece is crafted with a clean finish, thoughtful details, and a premium feel that makes everyday moments special.",
        "20 sec": "This is made for people who notice the small things. The finish feels refined, the design stays practical, and the overall look makes it easy to gift with confidence.",
    },
    "Offer": {
        "5 sec": "Choose your style today, and make your next gift feel truly personal.",
        "10 sec": "Choose your style today and create a gift that feels personal, premium, and ready for the occasion.",
        "20 sec": "If you are planning a celebration, event, or corporate gift, this is a simple way to make it feel more thoughtful, more polished, and more personal.",
    },
    "Call to action": {
        "5 sec": "Message us today to customize yours and make it special.",
        "10 sec": "Message us today to customize your piece, choose your style, and make your gift feel truly special.",
        "20 sec": "Ready to create something personal? Message us today, share your occasion, and we will help you choose a thoughtful gift that feels just right.",
    },
}

TUNING_PRESETS = {
    "soft": (0.65, 0.40, 21),
    "calm": (0.35, 0.60, 42),
    "corporate": (0.40, 0.65, 42),
    "luxury": (0.45, 0.55, 21),
    "excited": (0.80, 0.35, 7),
    "urgent": (0.75, 0.45, 7),
    "story": (0.55, 0.50, 21),
    "friendly": (0.50, 0.50, 21),
    "default": (0.50, 0.50, 0),
}

EMOTION_SCRIPT_TEMPLATES = {
    "soft": {
        "Intro": {
            "5 sec": "Here is a small gesture, made with warmth, care, and a personal touch.",
            "10 sec": "Here is a small gesture made with warmth, care, and the kind of detail that feels close to the heart.",
            "20 sec": "Some gifts feel special because they carry emotion. This one is made with warmth, care, and a personal touch that stays with the person receiving it.",
        },
        "Story": {
            "5 sec": "Some moments stay with us because they are simple, warm, and full of meaning.",
            "10 sec": "Some moments stay with us because they feel simple, warm, and full of meaning from the very beginning.",
            "20 sec": "Every thoughtful gesture has a quiet story behind it. A little care, a little memory, and a personal touch can turn something simple into something deeply meaningful.",
        },
        "Product": {
            "5 sec": "This piece feels gentle, personal, and made to hold a little emotion.",
            "10 sec": "This piece is made to feel gentle, personal, and meaningful, with details that carry quiet emotion.",
            "20 sec": "This piece is designed for moments that deserve softness and care. It feels personal, thoughtful, and made to carry a little emotion beautifully.",
        },
        "Offer": {
            "5 sec": "Create a personal gesture that feels warm, thoughtful, and made for them.",
            "10 sec": "Create a personal gesture that feels warm, thoughtful, and made specially for the person receiving it.",
            "20 sec": "If you want your gift to feel more personal, this is a beautiful way to add warmth, emotion, and a thoughtful touch to the occasion.",
        },
        "Call to action": {
            "5 sec": "Message us to create something personal, warm, and meaningful.",
            "10 sec": "Message us to create something personal, warm, and meaningful for your next special occasion.",
            "20 sec": "Message us today and share your occasion. We will help you create something warm, personal, and meaningful for someone special.",
        },
    },
    "luxury": {
        "Intro": {
            "5 sec": "Discover a refined gifting idea, crafted with elegance and premium detail.",
            "10 sec": "Discover a refined gifting idea crafted with elegant details, premium finishing, and a polished personal touch.",
            "20 sec": "For occasions that deserve something elevated, this piece brings together refined detail, premium finishing, and a polished look that feels elegant from the first glance.",
        },
        "Story": {
            "5 sec": "True elegance lives in the details, the finish, and the feeling it leaves behind.",
            "10 sec": "True elegance lives in the details, the finish, and the lasting impression a thoughtful piece can create.",
            "20 sec": "Luxury is not always loud. Sometimes it is found in clean finishing, refined details, and a thoughtful piece that feels effortless, polished, and memorable.",
        },
        "Product": {
            "5 sec": "A polished piece with premium finishing, refined detail, and elegant presence.",
            "10 sec": "A polished piece with premium finishing, refined detail, and an elegant presence made for memorable gifting.",
            "20 sec": "This piece is crafted for a premium gifting experience. The finish feels refined, the design looks polished, and every detail is made to leave an elegant impression.",
        },
        "Offer": {
            "5 sec": "Choose a premium style and make your next gift feel elevated.",
            "10 sec": "Choose a premium style and create a refined gift that feels elegant, polished, and personal.",
            "20 sec": "For corporate gifting, events, or special celebrations, choose a premium style that feels refined, polished, and thoughtfully made for the occasion.",
        },
        "Call to action": {
            "5 sec": "Message us to customize a refined gift with premium finishing.",
            "10 sec": "Message us to customize a refined gift with premium finishing and elegant personal details.",
            "20 sec": "Message us today to customize a refined gift with premium finishing, elegant details, and a polished look made for your occasion.",
        },
    },
    "urgent": {
        "Intro": {
            "5 sec": "Need a thoughtful gift quickly? Here is a beautiful option to consider now.",
            "10 sec": "Need a thoughtful gift quickly? Here is a beautiful option you can customize and plan without delay.",
            "20 sec": "If your occasion is coming up soon, do not leave gifting for the last minute. This is a thoughtful option you can customize quickly and make personal.",
        },
        "Story": {
            "5 sec": "The date is close, but the gift can still feel thoughtful.",
            "10 sec": "The date is close, but your gift can still feel thoughtful, personal, and beautifully planned.",
            "20 sec": "Even when time is short, the gift does not have to feel rushed. With the right personal details, you can still create something thoughtful and memorable.",
        },
        "Product": {
            "5 sec": "A ready-to-customize piece that looks polished and works beautifully for gifting.",
            "10 sec": "A ready-to-customize piece that looks polished, feels personal, and works beautifully for upcoming occasions.",
            "20 sec": "This is a practical choice when you need something soon but still want it to feel personal. It looks polished, feels thoughtful, and is easy to customize.",
        },
        "Offer": {
            "5 sec": "Book your customization now before the next gifting slot fills.",
            "10 sec": "Book your customization now and secure your gifting slot before the next occasion gets closer.",
            "20 sec": "If you have an event, celebration, or gifting deadline coming up, book your customization now so your order is planned and ready on time.",
        },
        "Call to action": {
            "5 sec": "Message us now to customize yours before slots fill up.",
            "10 sec": "Message us now to customize yours, choose your style, and secure your gifting slot.",
            "20 sec": "Message us now with your occasion and preferred style. We will help you customize your gift before the next available slots fill up.",
        },
    },
    "excited": {
        "Intro": {
            "5 sec": "This is exciting. A beautiful new gifting idea is here.",
            "10 sec": "This is exciting. A beautiful new gifting idea is here, and it is made to feel personal.",
            "20 sec": "This is exciting. A fresh gifting idea is here, full of personality, charm, and thoughtful details that make every occasion feel more fun.",
        },
        "Story": {
            "5 sec": "Every detail adds joy, color, and a little celebration.",
            "10 sec": "Every detail adds joy, color, and a little celebration, making the final gift feel full of life.",
            "20 sec": "The fun is in the details. From the first idea to the final finish, every part comes together to create something joyful, bright, and memorable.",
        },
        "Product": {
            "5 sec": "A fun, personal piece made to brighten the moment instantly.",
            "10 sec": "A fun, personal piece made to brighten the moment and make gifting feel fresh and exciting.",
            "20 sec": "This piece is made for moments that deserve energy and joy. It feels personal, looks beautiful, and adds a bright touch to any celebration.",
        },
        "Offer": {
            "5 sec": "Pick your favorite style and make your gift pop.",
            "10 sec": "Pick your favorite style, customize the details, and make your next gift pop beautifully.",
            "20 sec": "Choose your favorite style, add your personal details, and create a gift that feels fun, fresh, and perfect for the celebration.",
        },
        "Call to action": {
            "5 sec": "Message us now and let us create something exciting.",
            "10 sec": "Message us now, choose your favorite style, and let us create something exciting for you.",
            "20 sec": "Message us now with your occasion and favorite style. Let us create something exciting, personal, and ready to make the moment brighter.",
        },
    },
    "calm": {
        "Intro": {
            "5 sec": "Here is a simple, thoughtful gifting idea made with quiet care.",
            "10 sec": "Here is a simple, thoughtful gifting idea made with quiet care, clean details, and a personal touch.",
            "20 sec": "Here is a calm and thoughtful way to make gifting feel easier. Clean details, useful design, and a personal touch come together beautifully.",
        },
        "Story": {
            "5 sec": "Thoughtful gifting starts with small details and a clear intention.",
            "10 sec": "Thoughtful gifting starts with small details, clear intention, and a design that feels easy to appreciate.",
            "20 sec": "A good gift does not need to be complicated. With the right details and a calm sense of care, it can feel useful, thoughtful, and memorable.",
        },
        "Product": {
            "5 sec": "A clean, useful piece made with thoughtful and practical detail.",
            "10 sec": "A clean, useful piece made with thoughtful details, practical design, and a calm personal feel.",
            "20 sec": "This piece keeps the focus on thoughtful design and practical use. It feels clean, personal, and easy to gift for many different occasions.",
        },
        "Offer": {
            "5 sec": "Choose a simple style and make your gift feel thoughtful.",
            "10 sec": "Choose a simple style and make your gift feel thoughtful, personal, and easy to love.",
            "20 sec": "If you want a gift that feels personal without being overdone, choose a simple style and let the thoughtful details do the work.",
        },
        "Call to action": {
            "5 sec": "Message us to customize a simple, thoughtful gift.",
            "10 sec": "Message us to customize a simple, thoughtful gift that feels personal and easy to love.",
            "20 sec": "Message us today with your occasion and preferred style. We will help you create a simple, thoughtful gift that feels just right.",
        },
    },
}

CSS = """
:root {
  --studio-bg: #0b0f14;
  --studio-panel: #121821;
  --studio-panel-2: #182130;
  --studio-field: #0f1520;
  --studio-border: #263244;
  --studio-text: #edf3fb;
  --studio-muted: #95a3b8;
  --studio-accent: #38bdf8;
  --studio-accent-2: #a7f3d0;
}
html,
body,
gradio-app,
.main,
.app,
#root,
.contain,
.wrap {
  background: var(--studio-bg) !important;
}
.gradio-container {
  width: 100% !important;
  max-width: none !important;
  min-height: 100vh !important;
  margin: 0 !important;
  padding: 18px 18px 28px !important;
  background: var(--studio-bg) !important;
  color: var(--studio-text) !important;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
}
.studio-title,
.studio-grid {
  max-width: 1120px !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
.studio-title h1 {
  font-size: 26px !important;
  line-height: 1.2 !important;
  margin-bottom: 4px !important;
  color: var(--studio-text) !important;
}
.studio-title p {
  color: var(--studio-muted) !important;
  margin-top: 0 !important;
}
.studio-grid {
  gap: 16px !important;
}
.studio-panel {
  border: 1px solid var(--studio-border) !important;
  border-radius: 8px !important;
  background: var(--studio-panel) !important;
  padding: 14px !important;
  gap: 14px !important;
}
.studio-panel > .form,
.studio-panel .form,
.studio-panel .block,
.studio-panel .wrap {
  background: transparent !important;
  border-color: transparent !important;
  box-shadow: none !important;
}
.studio-panel label,
.studio-panel .wrap label {
  color: var(--studio-text) !important;
  background: transparent !important;
  font-weight: 650 !important;
  font-size: 13px !important;
  padding: 0 !important;
  margin-bottom: 6px !important;
}
.studio-panel label span,
.studio-panel .label-wrap span {
  background: transparent !important;
  color: var(--studio-text) !important;
  padding: 0 !important;
}
.studio-panel span[data-testid="block-info"],
.studio-panel label[data-testid="block-label"] {
  background: transparent !important;
  border: 0 !important;
  color: var(--studio-text) !important;
  box-shadow: none !important;
  padding: 0 !important;
  font-size: 13px !important;
  font-weight: 650 !important;
}
.studio-panel label[data-testid="block-label"] svg {
  display: none !important;
}
textarea,
input,
select,
.studio-panel [role="listbox"],
.studio-panel .wrap > div {
  background: var(--studio-field) !important;
  border-color: var(--studio-border) !important;
  color: var(--studio-text) !important;
  border-radius: 8px !important;
}
textarea {
  min-height: 168px !important;
}
.studio-panel .audio-container,
.studio-panel .file-preview,
.studio-panel .upload-container {
  background: var(--studio-field) !important;
  border: 1px dashed var(--studio-border) !important;
  color: var(--studio-muted) !important;
  border-radius: 8px !important;
}
.compact-button button {
  width: 104px !important;
  min-height: 42px !important;
  border-radius: 8px !important;
  background: var(--studio-panel-2) !important;
  border: 1px solid var(--studio-border) !important;
  color: var(--studio-text) !important;
  font-weight: 650 !important;
}
.compact-button {
  flex-grow: 0 !important;
  min-width: 104px !important;
}
.studio-panel button:not(.primary),
button.secondary {
  background: var(--studio-panel-2) !important;
  border: 1px solid var(--studio-border) !important;
  color: var(--studio-text) !important;
  border-radius: 8px !important;
}
button.primary {
  min-height: 48px !important;
  border-radius: 8px !important;
  background: var(--studio-accent) !important;
  color: #071018 !important;
  font-weight: 700 !important;
}
.secondary-note {
  color: var(--studio-muted) !important;
}
.studio-panel input[type="range"] {
  accent-color: var(--studio-accent) !important;
}
.studio-panel .generating,
.studio-panel .progress-bar {
  background: var(--studio-accent-2) !important;
}
.script-tabs,
.script-tabs > div {
  background: transparent !important;
  border-color: transparent !important;
}
.script-tabs button {
  min-height: 38px !important;
  background: var(--studio-panel-2) !important;
  border: 1px solid var(--studio-border) !important;
  color: var(--studio-muted) !important;
  border-radius: 8px !important;
  font-weight: 650 !important;
}
.script-tabs button[aria-selected="true"] {
  color: var(--studio-text) !important;
  border-color: var(--studio-accent) !important;
}

/* Light creator-studio theme. Keep this block last so it overrides older dark rules. */
:root {
  --studio-bg: #f5f7fb;
  --studio-panel: #ffffff;
  --studio-panel-2: #f1f5f9;
  --studio-field: #ffffff;
  --studio-border: #dbe3ef;
  --studio-text: #101828;
  --studio-muted: #667085;
  --studio-accent: #2563eb;
  --studio-accent-2: #14b8a6;
}
html,
body,
gradio-app,
.main,
.app,
#root,
.contain,
.wrap {
  background: var(--studio-bg) !important;
}
.gradio-container {
  background: var(--studio-bg) !important;
  color: var(--studio-text) !important;
  padding: 22px 22px 36px !important;
}
.studio-title {
  padding: 18px 22px !important;
  margin-bottom: 16px !important;
  border: 1px solid var(--studio-border) !important;
  border-radius: 12px !important;
  background: #ffffff !important;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.06) !important;
}
.studio-title h1 {
  color: #0f172a !important;
  font-size: 28px !important;
}
.studio-title p {
  color: var(--studio-muted) !important;
}
.studio-grid {
  align-items: flex-start !important;
  gap: 18px !important;
}
.studio-panel {
  background: var(--studio-panel) !important;
  border: 1px solid var(--studio-border) !important;
  border-radius: 12px !important;
  padding: 18px !important;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.06) !important;
}
.studio-panel h3 {
  color: #0f172a !important;
  font-size: 15px !important;
  margin: 2px 0 2px !important;
}
.studio-panel p {
  color: var(--studio-muted) !important;
  font-size: 13px !important;
  margin-top: 0 !important;
}
.studio-panel label,
.studio-panel span[data-testid="block-info"],
.studio-panel label[data-testid="block-label"] {
  color: #344054 !important;
}
textarea,
input,
select,
.studio-panel [role="listbox"],
.studio-panel .wrap > div {
  background: #ffffff !important;
  border-color: var(--studio-border) !important;
  color: #101828 !important;
}
textarea:focus,
input:focus {
  border-color: var(--studio-accent) !important;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12) !important;
}
.studio-panel .audio-container,
.studio-panel .file-preview,
.studio-panel .upload-container {
  background: #f8fafc !important;
  border: 1px dashed #cbd5e1 !important;
  color: var(--studio-muted) !important;
}
button.primary {
  background: var(--studio-accent) !important;
  color: #ffffff !important;
  border: 1px solid var(--studio-accent) !important;
  box-shadow: 0 10px 22px rgba(37, 99, 235, 0.18) !important;
}
.studio-panel button:not(.primary),
button.secondary,
.compact-button button,
.script-tabs button {
  background: #ffffff !important;
  border: 1px solid var(--studio-border) !important;
  color: #344054 !important;
}
.studio-panel button:hover,
.script-tabs button:hover {
  border-color: #93c5fd !important;
  background: #eff6ff !important;
}
.script-tabs button[aria-selected="true"] {
  color: #1d4ed8 !important;
  border-color: #93c5fd !important;
  background: #eff6ff !important;
}
.studio-panel input[type="range"] {
  accent-color: var(--studio-accent) !important;
}
/* Dark website Reel Studio system. */
:root {
  --studio-bg: #05070D;
  --studio-panel: #101424;
  --studio-raised: #171B2F;
  --studio-primary: #7C3AED;
  --studio-secondary: #6366F1;
  --studio-waveform: #22C55E;
  --studio-warning: #F59E0B;
  --studio-text: #F8FAFC;
  --studio-muted: #94A3B8;
  --studio-border: rgba(255,255,255,0.08);
  --studio-field: #0B1020;
  --studio-accent: #7C3AED;
  --studio-accent-2: #6366F1;
}
html, body, gradio-app, .main, .app, #root, .contain, .wrap { background: radial-gradient(circle at top left, rgba(124, 58, 237, 0.22), transparent 34%), radial-gradient(circle at 85% 10%, rgba(34, 197, 94, 0.12), transparent 28%), var(--studio-bg) !important; }
.gradio-container { background: transparent !important; color: var(--studio-text) !important; font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important; }
.reel-hero, .reel-flow, .reel-grid, .pipeline-shell { max-width: 1280px !important; margin-left: auto !important; margin-right: auto !important; }
.reel-hero { border: 1px solid var(--studio-border) !important; border-radius: 22px !important; background: linear-gradient(135deg, rgba(16,20,36,0.96), rgba(23,27,47,0.92)) !important; box-shadow: 0 24px 70px rgba(0,0,0,0.35) !important; }
.reel-hero h1, .studio-panel h2, .studio-panel h3 { color: var(--studio-text) !important; font-family: "Space Grotesk", Inter, ui-sans-serif, sans-serif !important; letter-spacing: 0 !important; }
.reel-hero p, .studio-panel p { color: var(--studio-muted) !important; }
.reel-flow strong { background: var(--studio-panel) !important; color: var(--studio-text) !important; border: 1px solid var(--studio-border) !important; box-shadow: 0 12px 30px rgba(0,0,0,0.22) !important; }
.studio-panel { border: 1px solid var(--studio-border) !important; border-radius: 18px !important; background: rgba(16, 20, 36, 0.94) !important; box-shadow: 0 18px 45px rgba(0,0,0,0.28) !important; }
.voice-panel { border-top: 5px solid var(--studio-waveform) !important; }
.script-panel { border-top: 5px solid var(--studio-primary) !important; }
.action-panel { border-top: 5px solid var(--studio-secondary) !important; }
.review-panel { border-top: 5px solid var(--studio-warning) !important; }
.media-panel { border-top: 5px solid #38BDF8 !important; }
.caption-panel { border-top: 5px solid var(--studio-waveform) !important; }
.export-panel { border-top: 5px solid var(--studio-primary) !important; }
.preview-panel { border-top: 5px solid var(--studio-secondary) !important; }
textarea, input, select, .studio-panel [role="listbox"], .studio-panel .wrap > div { background: var(--studio-field) !important; border: 1px solid var(--studio-border) !important; color: var(--studio-text) !important; border-radius: 12px !important; }
.studio-panel label, .studio-panel span[data-testid="block-info"], .studio-panel label[data-testid="block-label"] { color: var(--studio-text) !important; font-weight: 700 !important; }
button.primary { background: linear-gradient(135deg, var(--studio-primary), var(--studio-secondary)) !important; color: var(--studio-text) !important; border: 0 !important; border-radius: 12px !important; min-height: 50px !important; font-weight: 800 !important; box-shadow: 0 16px 30px rgba(124, 58, 237, 0.32) !important; }
button.secondary, .compact-button button, .studio-panel button:not(.primary) { background: var(--studio-raised) !important; border: 1px solid var(--studio-border) !important; color: var(--studio-text) !important; border-radius: 12px !important; min-height: 44px !important; font-weight: 700 !important; }
button:hover { border-color: rgba(124,58,237,0.65) !important; }
.script-tabs button[aria-selected="true"] { color: var(--studio-text) !important; border-color: var(--studio-primary) !important; background: rgba(124,58,237,0.28) !important; }
.studio-panel .audio-container, .studio-panel .upload-container, .studio-panel .file-preview { background: var(--studio-field) !important; border: 1px dashed rgba(255,255,255,0.16) !important; border-radius: 14px !important; }
.mono-note textarea, .mono-note input, .mono-note { font-family: "JetBrains Mono", Consolas, monospace !important; }
.phone-preview { min-height: 560px !important; border-radius: 28px !important; border: 1px solid rgba(255,255,255,0.14) !important; background: linear-gradient(180deg, #05070D, #111827) !important; box-shadow: inset 0 0 0 10px #090C14, 0 24px 60px rgba(0,0,0,0.45) !important; display: flex !important; align-items: center !important; justify-content: center !important; text-align: center !important; color: var(--studio-muted) !important; padding: 24px !important; }
.pipeline-shell { margin-top: 16px !important; }
@media (max-width: 860px) { .gradio-container { padding: 14px !important; } .phone-preview { min-height: 420px !important; } }

/* Immersive AI Studio website polish. Keep this last. */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
html, body, gradio-app, .main, .app, #root, .contain, .wrap {
  background:
    linear-gradient(180deg, rgba(5,7,13,0.55), #05070D 58%),
    radial-gradient(circle at 14% 8%, rgba(124,58,237,0.42), transparent 30%),
    radial-gradient(circle at 76% 2%, rgba(34,197,94,0.18), transparent 24%),
    radial-gradient(circle at 90% 44%, rgba(99,102,241,0.20), transparent 28%),
    #05070D !important;
}
.gradio-container {
  padding: 28px 28px 44px !important;
  background: transparent !important;
  color: #F8FAFC !important;
  font-family: Inter, ui-sans-serif, system-ui, sans-serif !important;
}
.immersive-hero, .studio-flow, .studio-console-title, .reel-grid, .pipeline-shell {
  max-width: 1320px !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
.immersive-hero {
  position: relative !important;
  overflow: hidden !important;
  min-height: 430px !important;
  padding: 28px !important;
  border: 1px solid rgba(255,255,255,0.10) !important;
  border-radius: 30px !important;
  background:
    linear-gradient(135deg, rgba(16,20,36,0.96), rgba(10,13,25,0.92)),
    radial-gradient(circle at 82% 20%, rgba(124,58,237,0.34), transparent 34%) !important;
  box-shadow: 0 34px 100px rgba(0,0,0,0.46), inset 0 1px 0 rgba(255,255,255,0.08) !important;
}
.immersive-hero::before {
  content: "";
  position: absolute;
  inset: 0;
  background-image: linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: linear-gradient(180deg, black, transparent 76%);
  pointer-events: none;
}
.hero-nav, .hero-layout, .hero-copy, .hero-device { position: relative; z-index: 1; }
.hero-nav { display: flex; align-items: center; justify-content: space-between; gap: 18px; margin-bottom: 42px; }
.brand-mark { display: flex; align-items: center; gap: 12px; font-family: "Space Grotesk", Inter, sans-serif; font-weight: 700; color: #F8FAFC; }
.brand-dot { width: 34px; height: 34px; border-radius: 12px; background: linear-gradient(135deg, #7C3AED, #6366F1); box-shadow: 0 0 35px rgba(124,58,237,0.55); }
.nav-pill { color: #94A3B8; font-size: 13px; border: 1px solid rgba(255,255,255,0.10); padding: 8px 12px; border-radius: 999px; background: rgba(255,255,255,0.04); }
.hero-layout { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(330px, 0.75fr); gap: 34px; align-items: center; }
.hero-kicker { display: inline-flex; align-items: center; gap: 8px; color: #22C55E; background: rgba(34,197,94,0.10); border: 1px solid rgba(34,197,94,0.25); border-radius: 999px; padding: 8px 12px; font: 700 12px/1 JetBrains Mono, monospace; text-transform: uppercase; }
.hero-copy h1 { margin: 18px 0 16px; max-width: 800px; color: #F8FAFC; font-family: "Space Grotesk", Inter, sans-serif; font-size: clamp(42px, 6vw, 78px); line-height: 0.92; letter-spacing: 0; }
.hero-copy p { max-width: 720px; color: #CBD5E1; font-size: 18px; line-height: 1.6; margin: 0 0 24px; }
.hero-actions { display: flex; gap: 12px; flex-wrap: wrap; margin: 22px 0 26px; }
.hero-action-primary, .hero-action-secondary { display: inline-flex; min-height: 44px; align-items: center; justify-content: center; padding: 0 16px; border-radius: 14px; font-weight: 800; }
.hero-action-primary { color: #F8FAFC; background: linear-gradient(135deg, #7C3AED, #6366F1); box-shadow: 0 16px 34px rgba(124,58,237,0.35); }
.hero-action-secondary { color: #F8FAFC; border: 1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.05); }
.hero-metrics { display: grid; grid-template-columns: repeat(3, minmax(120px, 1fr)); gap: 10px; max-width: 670px; }
.metric-card { border: 1px solid rgba(255,255,255,0.09); background: rgba(255,255,255,0.045); border-radius: 16px; padding: 14px; }
.metric-card b { display: block; color: #F8FAFC; font: 700 20px/1 JetBrains Mono, monospace; }
.metric-card span { display: block; margin-top: 6px; color: #94A3B8; font-size: 12px; }
.hero-device { justify-self: center; width: min(360px, 100%); aspect-ratio: 9/16; border-radius: 38px; padding: 16px; background: #05070D; border: 1px solid rgba(255,255,255,0.12); box-shadow: inset 0 0 0 10px #0A0E1A, 0 32px 70px rgba(0,0,0,0.55); }
.device-screen { height: 100%; border-radius: 26px; overflow: hidden; padding: 18px; background: linear-gradient(180deg, rgba(124,58,237,0.24), rgba(16,20,36,1) 45%, #05070D); display: flex; flex-direction: column; justify-content: space-between; }
.device-scene { min-height: 240px; border-radius: 22px; background: radial-gradient(circle at 50% 24%, rgba(245,158,11,0.48), transparent 26%), linear-gradient(160deg, rgba(248,250,252,0.14), rgba(255,255,255,0.03)); border: 1px solid rgba(255,255,255,0.12); }
.waveform { display: flex; gap: 5px; align-items: end; height: 70px; padding: 12px; border-radius: 16px; background: rgba(0,0,0,0.28); }
.waveform i { display: block; width: 7px; border-radius: 999px; background: #22C55E; box-shadow: 0 0 16px rgba(34,197,94,0.45); }
.waveform i:nth-child(1) { height: 22px; } .waveform i:nth-child(2) { height: 46px; } .waveform i:nth-child(3) { height: 34px; } .waveform i:nth-child(4) { height: 58px; } .waveform i:nth-child(5) { height: 28px; } .waveform i:nth-child(6) { height: 50px; } .waveform i:nth-child(7) { height: 38px; } .waveform i:nth-child(8) { height: 60px; }
.caption-chip { color: #F8FAFC; font-weight: 800; font-size: 14px; line-height: 1.3; padding: 10px 12px; border-radius: 14px; background: rgba(5,7,13,0.72); border: 1px solid rgba(255,255,255,0.12); }
.studio-flow { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-top: 16px !important; margin-bottom: 18px !important; }
.flow-card { min-height: 82px; padding: 14px; border-radius: 18px; border: 1px solid rgba(255,255,255,0.09); background: linear-gradient(180deg, rgba(16,20,36,0.96), rgba(23,27,47,0.82)); box-shadow: 0 16px 34px rgba(0,0,0,0.25); }
.flow-card b { display: block; color: #F8FAFC; font-family: "Space Grotesk", Inter, sans-serif; font-size: 15px; }
.flow-card span { display: block; color: #94A3B8; margin-top: 6px; font-size: 12px; line-height: 1.35; }
.studio-console-title { margin: 26px auto 12px !important; color: #F8FAFC; font-family: "Space Grotesk", Inter, sans-serif; font-size: 26px; font-weight: 700; }
.reel-grid, .pipeline-shell { gap: 18px !important; align-items: start !important; }
.studio-panel { position: relative !important; overflow: hidden !important; padding: 20px !important; border-radius: 22px !important; background: linear-gradient(180deg, rgba(16,20,36,0.96), rgba(16,20,36,0.86)) !important; border: 1px solid rgba(255,255,255,0.09) !important; box-shadow: 0 24px 60px rgba(0,0,0,0.30), inset 0 1px 0 rgba(255,255,255,0.04) !important; }
.studio-panel::after { content: ""; position: absolute; inset: 0; pointer-events: none; background: linear-gradient(135deg, rgba(255,255,255,0.07), transparent 32%); opacity: 0.42; }
.studio-panel > * { position: relative; z-index: 1; }
.studio-panel h2 { margin-bottom: 6px !important; }
.studio-panel p { color: #94A3B8 !important; }
textarea, input, select, .studio-panel [role="listbox"], .studio-panel .wrap > div { background: rgba(5,7,13,0.68) !important; border: 1px solid rgba(255,255,255,0.10) !important; color: #F8FAFC !important; border-radius: 14px !important; }
textarea::placeholder, input::placeholder { color: rgba(148,163,184,0.74) !important; }
button.primary { background: linear-gradient(135deg, #7C3AED, #6366F1) !important; box-shadow: 0 18px 38px rgba(124,58,237,0.38) !important; }
.phone-preview { min-height: 620px !important; border-radius: 34px !important; background: linear-gradient(180deg, rgba(124,58,237,0.22), #05070D 52%) !important; }
@media (max-width: 980px) { .hero-layout { grid-template-columns: 1fr; } .hero-device { width: min(320px, 100%); } .studio-flow { grid-template-columns: 1fr; } .hero-metrics { grid-template-columns: 1fr; } }
/* Final dark-surface repair: remove Gradio white defaults. */
.gradio-container,
.gradio-container .main,
.gradio-container .contain,
.gradio-container .wrap,
.gradio-container .block,
.gradio-container .form,
.gradio-container .panel,
.gradio-container .tabs,
.gradio-container .tabitem,
.gradio-container .tab-nav,
.gradio-container .accordion,
.gradio-container details,
.gradio-container summary,
.gradio-container fieldset,
.gradio-container [data-testid="block-label"],
.gradio-container [data-testid="block-info"] {
  background: transparent !important;
  color: #F8FAFC !important;
  border-color: rgba(255,255,255,0.08) !important;
  box-shadow: none !important;
}
.gradio-container .block,
.gradio-container .form,
.gradio-container .tabs,
.gradio-container .tabitem,
.gradio-container details {
  background-color: rgba(16,20,36,0.58) !important;
  border-radius: 16px !important;
}
.gradio-container .wrap > div,
.gradio-container .wrap > label,
.gradio-container label,
.gradio-container textarea,
.gradio-container input,
.gradio-container select,
.gradio-container [role="textbox"],
.gradio-container [role="listbox"],
.gradio-container [role="combobox"],
.gradio-container .dropdown,
.gradio-container .file-preview,
.gradio-container .upload-container,
.gradio-container .audio-container,
.gradio-container .empty,
.gradio-container .table-wrap {
  background: rgba(5,7,13,0.74) !important;
  color: #F8FAFC !important;
  border-color: rgba(255,255,255,0.10) !important;
}
.gradio-container [role="option"],
.gradio-container ul,
.gradio-container li {
  background: #101424 !important;
  color: #F8FAFC !important;
}
.gradio-container svg,
.gradio-container path {
  color: #94A3B8 !important;
  stroke: currentColor !important;
}
.gradio-container button {
  color: #F8FAFC !important;
}
.gradio-container ::placeholder {
  color: rgba(148,163,184,0.72) !important;
}
/* Mood monitor reel director panel. */
.mood-monitor {
  margin: 14px 0 16px;
  padding: 16px;
  border-radius: 20px;
  border: 1px solid rgba(255,255,255,0.10);
  background: linear-gradient(180deg, rgba(5,7,13,0.74), rgba(16,20,36,0.82));
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.06), 0 18px 44px rgba(0,0,0,0.24);
}
.mood-monitor-head { display: flex; align-items: start; justify-content: space-between; gap: 14px; margin-bottom: 14px; }
.monitor-kicker { display: block; color: #22C55E; font: 700 11px/1 JetBrains Mono, monospace; text-transform: uppercase; margin-bottom: 7px; }
.mood-monitor h3 { margin: 0; color: #F8FAFC; font-family: "Space Grotesk", Inter, sans-serif; font-size: 26px; line-height: 1; }
.monitor-chip { color: #C4B5FD; border: 1px solid rgba(124,58,237,0.45); background: rgba(124,58,237,0.16); padding: 8px 10px; border-radius: 999px; font: 700 11px/1 JetBrains Mono, monospace; white-space: nowrap; }
.mood-scope { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-bottom: 14px; }
.mood-scope div { padding: 10px; border-radius: 14px; background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.07); }
.mood-scope b { display: block; color: #F8FAFC; font-size: 12px; line-height: 1.2; }
.mood-scope span { display: block; margin-top: 5px; color: #94A3B8; font: 600 10px/1 JetBrains Mono, monospace; text-transform: uppercase; }
.mood-signal { height: 72px; display: flex; align-items: center; gap: 7px; padding: 10px 12px; border-radius: 16px; background: rgba(0,0,0,0.24); border: 1px solid rgba(255,255,255,0.07); margin-bottom: 14px; }
.mood-signal i { width: 7px; border-radius: 999px; background: linear-gradient(180deg,#22C55E,#7C3AED); box-shadow: 0 0 18px rgba(34,197,94,0.32); }
.mood-bars { display: grid; gap: 10px; }
.mood-meter-top { display: flex; justify-content: space-between; color: #CBD5E1; font-size: 12px; margin-bottom: 6px; }
.mood-meter-top b { color: #F8FAFC; font-family: JetBrains Mono, monospace; }
.mood-track { height: 8px; border-radius: 999px; background: rgba(255,255,255,0.08); overflow: hidden; }
.mood-track i { display: block; height: 100%; border-radius: inherit; }
.mood-directive { margin-top: 14px; padding: 12px; border-left: 3px solid #F59E0B; border-radius: 12px; background: rgba(245,158,11,0.08); }
.mood-directive b { display: block; color: #F8FAFC; margin-bottom: 5px; }
.mood-directive span { color: #CBD5E1; line-height: 1.45; }
@media (max-width: 680px) { .mood-scope { grid-template-columns: 1fr; } .mood-monitor-head { flex-direction: column; } }"""



def get_model():
    global MODEL
    if MODEL is None:
        MODEL = load_model()
    return MODEL


def voice_owner(filename):
    stem = Path(filename).stem
    if " - " in stem:
        return stem.split(" - ", 1)[0].strip()
    return "Unassigned"


def voice_owner_choices():
    if not INPUT_DIR.exists():
        return ["All"]
    owners = sorted({voice_owner(path.name) for path in INPUT_DIR.iterdir() if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES})
    return owners or ["All"]


def reference_choices(owner=None):
    if not INPUT_DIR.exists():
        return []
    refs = [path.name for path in sorted(INPUT_DIR.iterdir()) if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES]
    if owner and owner != "All":
        refs = [name for name in refs if voice_owner(name) == owner]
    return refs


def output_choices():
    if not OUTPUT_DIR.exists():
        return []
    files = sorted(OUTPUT_DIR.rglob("*.wav"), key=lambda path: path.stat().st_mtime, reverse=True)
    files = [
        path for path in files
        if not path.name.startswith("pause-")
        and "_cache" not in path.parts
        and not path.parent.name.startswith("tmp")
        and path.name != "reference_chatterbox_24k.wav"
    ]
    return [str(path.relative_to(OUTPUT_DIR)) for path in files[:50]]


def default_reference():
    choices = reference_choices()
    return choices[0] if choices else None


def safe_label(value):
    label = re.sub(r"[^A-Za-z0-9_-]+", "-", (value or "neutral").strip()).strip("-")
    return label[:40] or "neutral"


def resolve_mood(mood, custom_mood):
    if mood == "custom":
        return custom_mood or "custom"
    return mood or "neutral"


def emotion_key(value):
    tone = (value or "").lower()
    if any(word in tone for word in ["soft", "emotional", "thankful"]):
        return "soft"
    if any(word in tone for word in ["calm", "informative"]):
        return "calm"
    if any(word in tone for word in ["corporate", "gifting", "event favour"]):
        return "corporate"
    if any(word in tone for word in ["premium", "luxury"]):
        return "luxury"
    if any(word in tone for word in ["excited", "happy"]):
        return "excited"
    if any(word in tone for word in ["urgency", "urgent", "call to action"]):
        return "urgent"
    if any(word in tone for word in ["story", "storytell"]):
        return "story"
    if any(word in tone for word in ["friendly", "conversational", "warm"]):
        return "friendly"
    return "default"


def tuning_for(value):
    return TUNING_PRESETS.get(emotion_key(value), TUNING_PRESETS["default"])


def target_mood_for(value):
    key = emotion_key(value)
    return key if key in MOOD_PRESETS else "neutral"


def voice_label(filename):
    stem = Path(filename).stem
    return stem.split(" - ", 1)[1].strip() if " - " in stem else stem


def mood_from_reference(filename):
    if not filename:
        return gr.update(), gr.update(), gr.update(), gr.update(), gr.update(), "Reference cleared."
    label = voice_label(filename)
    target_mood = target_mood_for(label)
    expression, stability, seed_value = tuning_for(target_mood)
    note = f"Voice source selected: {label}. Target mood set to {target_mood}. You can change it."
    return (
        gr.update(value=target_mood),
        gr.update(value="", visible=False),
        gr.update(value=expression),
        gr.update(value=stability),
        gr.update(value=seed_value),
        note,
    )


def owner_changed(owner):
    choices = reference_choices(owner)
    value = choices[0] if choices else None
    mood_update, custom_update, expr_update, stability_update, seed_update, note = mood_from_reference(value)
    return gr.update(choices=choices, value=value), mood_update, custom_update, expr_update, stability_update, seed_update, f"Showing {len(choices)} voice source(s) for {owner}. {note}"


def mood_changed(mood, custom_mood):
    label = resolve_mood(mood, custom_mood)
    expression, stability, seed_value = tuning_for(label)
    note = f"Recommended tuning applied for {label}: Expression {expression}, Stability {stability}, Seed {seed_value}."
    return gr.update(visible=mood == "custom"), gr.update(value=expression), gr.update(value=stability), gr.update(value=seed_value), note

def mood_monitor_html(mood, custom_mood, duration, purpose, scene_pacing, caption_style):
    label = resolve_mood(mood, custom_mood)
    key = emotion_key(label)
    profiles = {
        "neutral": (42, 58, 76, "Balanced narration", "Clean read for product context and general reels."),
        "warm": (48, 82, 70, "Trust builder", "Softer delivery for gifting, testimonials, and personal product stories."),
        "calm": (30, 78, 84, "Explainer flow", "Steady tone for walkthroughs, candle details, and educational narration."),
        "soft": (36, 86, 66, "Emotional close-up", "Gentle phrasing for intimate product moments and warm reels."),
        "happy": (72, 76, 60, "Bright showcase", "Friendly energy for lifestyle shots and cheerful product reveals."),
        "excited": (88, 62, 52, "Launch energy", "High hook strength for fast cuts, promos, and scroll-stopping intros."),
        "confident": (66, 58, 82, "Founder voice", "Clear authority for premium claims, offers, and brand messages."),
        "sales": (76, 54, 74, "Conversion push", "Sharper delivery for offers, calls to action, and deadline-driven posts."),
        "storytelling": (62, 80, 58, "Narrative arc", "More expressive phrasing for emotional scripts and before-after reels."),
        "luxury": (44, 66, 88, "Premium polish", "Controlled pacing for elegant product shots and refined candle visuals."),
        "urgent": (92, 42, 62, "Urgent hook", "Fast signal for limited offers, reminders, and short CTA edits."),
        "custom": (58, 64, 68, "Custom direction", "Custom mood selected. Keep a short test clip before long narration."),
    }
    energy, warmth, clarity, role, note = profiles.get(key, profiles["custom"])
    pacing = scene_pacing or "Balanced 2-3 sec scenes"
    caption = caption_style or "Clean studio"
    goal = purpose or "Product"
    length = duration or "10 sec"
    def bar(name, value, color):
        return (
            f'<div class="mood-meter"><div class="mood-meter-top"><span>{html.escape(name)}</span>'
            f'<b>{int(value)}%</b></div><div class="mood-track"><i style="width:{int(value)}%; background:{color};"></i></div></div>'
        )
    signal = "".join(f'<i style="height:{h}px"></i>' for h in [22, 42, 30, 58, 36, 64, 28, 50, 34, 46, 24, 40])
    return f'''
    <div class="mood-monitor">
      <div class="mood-monitor-head">
        <div><span class="monitor-kicker">Mood monitor</span><h3>{html.escape(label.title())}</h3></div>
        <div class="monitor-chip">{html.escape(role)}</div>
      </div>
      <div class="mood-scope">
        <div><b>{html.escape(goal)}</b><span>reel goal</span></div>
        <div><b>{html.escape(length)}</b><span>voice target</span></div>
        <div><b>{html.escape(caption)}</b><span>caption lane</span></div>
      </div>
      <div class="mood-signal">{signal}</div>
      <div class="mood-bars">
        {bar("Hook energy", energy, "linear-gradient(90deg,#7C3AED,#6366F1)")}
        {bar("Warmth", warmth, "linear-gradient(90deg,#22C55E,#84CC16)")}
        {bar("Clarity", clarity, "linear-gradient(90deg,#38BDF8,#6366F1)")}
      </div>
      <div class="mood-directive"><b>Reel direction</b><span>{html.escape(note)} Match cuts to {html.escape(pacing.lower())}.</span></div>
    </div>
    '''

def suggest_script(mood, custom_mood, duration, purpose):
    label = resolve_mood(mood, custom_mood)
    emotion = emotion_key(label)
    script_emotion = {
        "corporate": "luxury",
        "story": "soft",
        "friendly": "calm",
    }.get(emotion, emotion)
    templates = EMOTION_SCRIPT_TEMPLATES.get(script_emotion)
    if templates:
        base = templates.get(purpose or "Intro", templates["Intro"]).get(duration or "10 sec")
    else:
        base = SCRIPT_TEMPLATES.get(purpose or "Intro", SCRIPT_TEMPLATES["Intro"]).get(duration or "10 sec")
    return base[:MAX_TEXT_CHARS]


def openrouter_headers(api_key=None):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def fetch_openrouter_models(api_key):
    req = urllib.request.Request(OPENROUTER_MODELS_URL, headers=openrouter_headers(api_key))
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        ids = [item.get("id") for item in payload.get("data", []) if item.get("id")]
        ids = sorted(ids)
        choices = ids or OPENROUTER_DEFAULT_MODELS
        return gr.update(choices=choices, value=choices[0]), f"Loaded {len(choices)} OpenRouter models."
    except Exception as exc:
        return gr.update(choices=OPENROUTER_DEFAULT_MODELS, value=OPENROUTER_DEFAULT_MODELS[0]), f"Model fetch failed; using defaults. {exc}"


def ai_suggest_script(api_key, model, brief, mood, custom_mood, duration, purpose):
    if not api_key or not api_key.strip():
        return suggest_script(mood, custom_mood, duration, purpose), "OpenRouter key missing. Used local template instead."
    model = model or OPENROUTER_DEFAULT_MODELS[0]
    target_mood = resolve_mood(mood, custom_mood)
    local_example = suggest_script(mood, custom_mood, duration, purpose)
    prompt = (
        f"Write one short voiceover script for an Instagram reel.\n"
        f"Target mood: {target_mood}\n"
        f"Purpose: {purpose}\n"
        f"Approx duration: {duration}\n"
        f"Max characters: {MAX_TEXT_CHARS}\n"
        f"Customer input: {(brief or '').strip() or 'personalized gifting and custom products'}\n"
        f"Style reference: {local_example}\n\n"
        "Return only the final narration text. No quotes, no bullets, no explanation."
    )
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You write concise, natural, emotionally matched short-form voiceover scripts."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.8,
        "max_tokens": 120,
    }
    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        data=json.dumps(body).encode("utf-8"),
        headers=openrouter_headers(api_key),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        text = payload["choices"][0]["message"]["content"].strip().strip('"')
        text = re.sub(r"\s+", " ", text)
        if not text:
            raise ValueError("empty AI response")
        return text[:MAX_TEXT_CHARS], f"AI script generated with OpenRouter model: {model}"
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        return suggest_script(mood, custom_mood, duration, purpose), f"OpenRouter failed ({exc.code}); used local template. {detail}"
    except Exception as exc:
        return suggest_script(mood, custom_mood, duration, purpose), f"OpenRouter failed; used local template. {exc}"


def load_output_audio(filename):
    if not filename:
        return None, "Select an existing generated output to play."
    path = (OUTPUT_DIR / filename).resolve()
    if not path.exists() or OUTPUT_DIR.resolve() not in path.parents:
        return None, "Generated output not found."
    return str(path), f"Playing existing output only: {path}\nThis does not generate new speech."


def generated_reference_changed(filename, enabled=False):
    if not filename:
        return "No previous generated voice source selected."
    if enabled:
        return (
            f"Experimental source enabled: {filename}\n"
            "Type new text in Single clip or Long script, then press Generate. "
            "If it repeats the source words, switch back to the original Rachna voice source."
        )
    return (
        f"Generated output selected for review: {filename}\n"
        "Generation will still use the original voice source unless you enable the experimental checkbox."
    )


def resolve_reference(saved_reference, uploaded_reference=None, generated_reference=None, use_generated_reference=False):
    if uploaded_reference:
        return Path(uploaded_reference)
    if generated_reference and use_generated_reference:
        path = (OUTPUT_DIR / generated_reference).resolve()
        if not path.exists() or OUTPUT_DIR.resolve() not in path.parents:
            raise ValueError("Generated voice source not found.")
        return path
    if saved_reference:
        return INPUT_DIR / saved_reference
    return None


def reference_source_note(saved_reference, uploaded_reference=None, generated_reference=None, use_generated_reference=False):
    if uploaded_reference:
        return "Reference used: uploaded override."
    if generated_reference and use_generated_reference:
        return f"Reference used: experimental generated output: {generated_reference}."
    if generated_reference and not use_generated_reference and saved_reference:
        return f"Reference used: original voice source: {saved_reference}. Experimental output ignored."
    if saved_reference:
        return f"Reference used: original voice source: {saved_reference}."
    return "Reference audio is required."


def choose_long_script(short_text, long_text):
    short_script = (short_text or "").strip()
    long_script = (long_text or "").strip()
    if short_script and long_script and short_script != long_script:
        return None, None, (
            "Two different scripts are filled. Clear one field before generating long voice.\n"
            f"Single clip starts: {short_script[:120]}\n"
            f"Long script starts: {long_script[:120]}"
        )
    if long_script:
        return long_script, "Long script", None
    if short_script:
        return short_script, "Single clip script", None
    return None, None, "Script is required. Type or paste the narration text first."


def split_long_text(value, max_chars):
    parts = re.split(r"(?<=[.!?])\s+", (value or "").strip())
    chunks = []
    current = ""
    for part in [p.strip() for p in parts if p.strip()]:
        if len(part) > max_chars:
            words = part.split()
            for word in words:
                candidate = f"{current} {word}".strip()
                if len(candidate) > max_chars and current:
                    chunks.append(current)
                    current = word
                else:
                    current = candidate
            continue
        candidate = f"{current} {part}".strip()
        if len(candidate) > max_chars and current:
            chunks.append(current)
            current = part
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def cached_chunk_path(reference, text, mood_label, exaggeration, cfg_weight, seed):
    reference = Path(reference).resolve()
    stat = reference.stat()
    payload = {
        "reference": str(reference),
        "reference_size": stat.st_size,
        "reference_mtime": int(stat.st_mtime),
        "text": text.strip(),
        "mood": mood_label,
        "exaggeration": round(float(exaggeration), 3),
        "cfg_weight": round(float(cfg_weight), 3),
        "seed": int(seed) if seed else 0,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return CHUNK_CACHE_DIR / f"{digest}.wav"


def concat_wavs(paths, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = [Path(path) for path in paths if Path(path).exists()]
    if not paths:
        raise ValueError("No chunk WAV files to combine")
    with wave.open(str(paths[0]), "rb") as first:
        params = first.getparams()
        silence_frames = int(first.getframerate() * 0.35)
        silence = b"\x00" * silence_frames * first.getnchannels() * first.getsampwidth()
    with wave.open(str(output), "wb") as out:
        out.setparams(params)
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as src:
                if src.getparams()[:3] != params[:3]:
                    raise ValueError(f"Chunk WAV format mismatch: {path}")
                out.writeframes(src.readframes(src.getnframes()))
            if index != len(paths) - 1:
                out.writeframes(silence)


def generate_long_cached(saved_reference, uploaded_reference, generated_reference, use_generated_reference, short_text, long_text, mood, custom_mood, chunk_preset, exaggeration, cfg_weight, seed, progress=gr.Progress(track_tqdm=True)):
    reference = resolve_reference(saved_reference, uploaded_reference, generated_reference, use_generated_reference)
    if reference is None:
        return None, "Reference audio is required."
    script_text, script_source, script_error = choose_long_script(short_text, long_text)
    if script_error:
        return None, script_error
    max_chars = LONG_CHUNK_PRESETS.get(chunk_preset, 140)
    chunks = split_long_text(script_text, max_chars)
    if not chunks:
        return None, "No script chunks found."
    mood_label = safe_label(resolve_mood(mood, custom_mood))
    run_dir = OUTPUT_DIR / f"long-{time.strftime('%Y%m%d-%H%M%S')}-{mood_label}"
    run_dir.mkdir(parents=True, exist_ok=True)
    CHUNK_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    model = get_model()
    copied_paths = []
    manifest = []
    cache_hits = 0
    try:
        for index, chunk in enumerate(chunks, start=1):
            progress((index - 1) / len(chunks), desc=f"Chunk {index}/{len(chunks)}")
            cached = cached_chunk_path(reference, chunk, mood_label, exaggeration, cfg_weight, seed)
            chunk_out = run_dir / f"{index:02d}-{mood_label}.wav"
            item = {"index": index, "text": chunk, "cache": str(cached), "output": str(chunk_out)}
            if cached.exists():
                shutil.copy2(cached, chunk_out)
                item["status"] = "cache-hit"
                cache_hits += 1
            else:
                metrics = generate_audio(
                    reference=Path(reference),
                    text=chunk,
                    output=cached,
                    overwrite=True,
                    exaggeration=float(exaggeration),
                    cfg_weight=float(cfg_weight),
                    seed=int(seed) if seed else None,
                    model=model,
                )
                shutil.copy2(cached, chunk_out)
                item["status"] = "generated"
                item["metrics"] = metrics
            copied_paths.append(chunk_out)
            manifest.append(item)
            (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        final = run_dir / "combined-long-voice.wav"
        concat_wavs(copied_paths, final)
        progress(1.0, desc="Done")
        preview = script_text[:180]
        note = reference_source_note(saved_reference, uploaded_reference, generated_reference, use_generated_reference)
        return str(final), f"{note}\nLong voice ready: {final}\nText source: {script_source}. Chunks: {len(chunks)}. Cache hits: {cache_hits}. Generated: {len(chunks) - cache_hits}.\nText used: {preview}"
    except Exception as exc:
        return None, f"{exc}\n{traceback.format_exc(limit=2)}"


def infer(saved_reference, uploaded_reference, generated_reference, use_generated_reference, text, mood, custom_mood, exaggeration, cfg_weight, seed, progress=gr.Progress(track_tqdm=True)):
    progress(0.02, desc="Checking input")
    reference = resolve_reference(saved_reference, uploaded_reference, generated_reference, use_generated_reference)
    if reference is None:
        return None, "Reference audio is required."
    if not (text or "").strip():
        return None, "Script is required. Type or paste the narration text first."
    if len((text or "").strip()) > MAX_TEXT_CHARS:
        return None, f"Text is too long for CPU generation. Use {MAX_TEXT_CHARS} characters or less for each clip."
    try:
        mood_label = safe_label(resolve_mood(mood, custom_mood))
        out = OUTPUT_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{mood_label}.wav"
        progress(0.08, desc="Loading model")
        model = get_model()
        progress(0.20, desc="Preparing reference")
        metrics = generate_audio(
            reference=Path(reference),
            text=text,
            output=out,
            overwrite=True,
            exaggeration=float(exaggeration),
            cfg_weight=float(cfg_weight),
            seed=int(seed) if seed else None,
            model=model,
        )
        progress(1.0, desc="Done")
        note = reference_source_note(saved_reference, uploaded_reference, generated_reference, use_generated_reference)
        return str(out), f"{note}\nGenerated from current Script text: {(text or '').strip()[:180]}\n" + str(metrics)
    except Exception as exc:
        return None, f"{exc}\n{traceback.format_exc(limit=2)}"



def file_count(value):
    if not value:
        return 0
    if isinstance(value, (list, tuple)):
        return len(value)
    return 1


def prepare_reel_plan(media_files, voice_track, product_brief, reel_template, scene_pacing, caption_enabled, caption_style, caption_position, export_format, fps, output_name):
    media_total = file_count(media_files)
    missing = []
    if media_total == 0:
        missing.append("product photos or videos")
    if not voice_track:
        missing.append("a generated voice track")
    if missing:
        return "Add " + " and ".join(missing) + " before rendering the reel."
    brief = (product_brief or "").strip() or "No product brief added."
    caption_line = "on" if caption_enabled else "off"
    name = (output_name or "instagram-reel").strip() or "instagram-reel"
    return (
        f"Reel plan ready for backend render.\n"
        f"Media files: {media_total}\n"
        f"Voice track: {voice_track}\n"
        f"Template: {reel_template}; pacing: {scene_pacing}\n"
        f"Captions: {caption_line}; style: {caption_style}; position: {caption_position}\n"
        f"Export: {export_format} at {int(fps or 30)} fps\n"
        f"Output name: {safe_label(name)}.mp4\n"
        f"Product brief: {brief[:220]}\n\n"
        "Next backend step: wire this plan into FFmpeg/MoviePy to create a 1080x1920 reel."
    )
with gr.Blocks(title="Reel Studio") as demo:
    gr.HTML("""
    <section class="immersive-hero">
      <div class="hero-nav">
        <div class="brand-mark"><span class="brand-dot"></span><span>Reel Studio</span></div>
        <div class="nav-pill">Local voice engine online</div>
      </div>
      <div class="hero-layout">
        <div class="hero-copy">
          <div class="hero-kicker">Chatterbox + FFmpeg/MoviePy pipeline</div>
          <h1>Build narrated product reels inside one AI studio.</h1>
          <p>Clone the voice, drop candle photos or phone clips, shape captions, and prepare a vertical Instagram reel without making the customer think through the technical workflow.</p>
          <div class="hero-actions">
            <span class="hero-action-primary">Start with voice</span>
            <span class="hero-action-secondary">Then build the reel</span>
          </div>
          <div class="hero-metrics">
            <div class="metric-card"><b>CPU</b><span>Local voice generation</span></div>
            <div class="metric-card"><b>9:16</b><span>Instagram Reel canvas</span></div>
            <div class="metric-card"><b>MP4</b><span>FFmpeg/MoviePy target</span></div>
          </div>
        </div>
        <div class="hero-device">
          <div class="device-screen">
            <div class="device-scene"></div>
            <div class="waveform"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
            <div class="caption-chip">Premium soy candles, narrated in Rachna's voice.</div>
          </div>
        </div>
      </div>
    </section>
    """)
    gr.HTML("""
    <section class="studio-flow">
      <div class="flow-card"><b>Voice clone</b><span>Generate or select the narration track.</span></div>
      <div class="flow-card"><b>Media</b><span>Add photos, phone clips, and product visuals.</span></div>
      <div class="flow-card"><b>Captions</b><span>Choose style, placement, and readability.</span></div>
      <div class="flow-card"><b>Preview</b><span>Assemble the 1080 x 1920 reel plan.</span></div>
      <div class="flow-card"><b>Export</b><span>Prepare the MP4 render settings.</span></div>
    </section>
    <div class="studio-console-title">Studio console</div>
    """)
    owner_options = voice_owner_choices()
    initial_owner = owner_options[0] if owner_options else "All"
    ref_options = reference_choices(initial_owner)
    initial_ref = ref_options[0] if ref_options else None
    initial_voice_label = voice_label(initial_ref) if initial_ref else ""
    initial_target_mood = target_mood_for(initial_voice_label)
    initial_expression, initial_stability, initial_seed = tuning_for(initial_target_mood)
    with gr.Row(elem_classes=["reel-grid"]):
        with gr.Column(scale=7):
            with gr.Group(elem_classes=["studio-panel", "voice-panel"]):
                gr.Markdown("## Voice clone\nChoose the original reference, write the line, and generate the voice track for the reel.")
                voice_owner_select = gr.Dropdown(label="Voice owner", choices=owner_options, value=initial_owner)
                with gr.Row():
                    saved_ref = gr.Dropdown(label="Original voice source", choices=ref_options, value=initial_ref, scale=5)
                    refresh_refs = gr.Button("Refresh voices", variant="secondary", scale=1, elem_classes=["compact-button"])
                with gr.Tabs(elem_classes=["script-tabs"]):
                    with gr.Tab("Short voice"):
                        text = gr.Textbox(label="Narration text", lines=5, max_lines=7, placeholder="Our handcrafted soy candles combine luxury ingredients with high-quality glass jars for a modern, elegant glow.", max_length=MAX_TEXT_CHARS)
                    with gr.Tab("Long voice"):
                        long_text = gr.Textbox(label="Long narration text", lines=6, max_lines=10, placeholder="Paste longer narration here. The voice engine splits it into cached chunks and combines the result.")
                ref = gr.Audio(label="Temporary upload override", sources=["upload"], type="filepath")
                with gr.Accordion("Advanced voice source", open=False):
                    gr.Markdown("Generated outputs can repeat old words. Keep this off unless you are testing voice-to-voice behavior.")
                    with gr.Row():
                        generated_ref = gr.Dropdown(label="Generated output source", choices=output_choices(), value=None, scale=5)
                        refresh_generated_ref = gr.Button("Refresh", variant="secondary", scale=1, elem_classes=["compact-button"])
                    use_generated_ref = gr.Checkbox(label="Use generated output as source", value=False)
            with gr.Group(elem_classes=["studio-panel", "media-panel"]):
                gr.Markdown("## Media bin\nAdd candle photos, product clips, phone videos, and brand visuals. These will become the vertical reel scenes.")
                media_files = gr.File(label="Product photos and videos", file_count="multiple", file_types=[".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".m4v"])
                product_brief = gr.Textbox(label="Product or offer brief", lines=3, max_lines=5, placeholder="Soy candles in premium glass jars, warm luxury feel, Instagram reel for gifting buyers.")
                with gr.Row():
                    reel_template = gr.Dropdown(label="Reel structure", choices=["Product reveal", "Storytelling", "Offer / call to action", "Behind the scenes", "Before / after"], value="Product reveal")
                    scene_pacing = gr.Dropdown(label="Scene pacing", choices=["Calm 4-5 sec scenes", "Balanced 2-3 sec scenes", "Fast 1-2 sec cuts"], value="Balanced 2-3 sec scenes")
        with gr.Column(scale=5):
            with gr.Group(elem_classes=["studio-panel", "action-panel"]):
                gr.Markdown("## Voice direction\nPick the speaking mood. The controls stay tucked away unless you want fine tuning.")
                mood = gr.Dropdown(label="Mood", choices=MOOD_PRESETS, value=initial_target_mood)
                mood_monitor = gr.HTML(mood_monitor_html(initial_target_mood, "", "10 sec", "Product", "Balanced 2-3 sec scenes", "Clean studio"))
                custom_mood = gr.Textbox(label="Custom mood", value="", placeholder="e.g. premium calm", lines=1, max_lines=1, visible=False)
                with gr.Row():
                    duration = gr.Dropdown(label="Script length", choices=DURATION_PRESETS, value="10 sec")
                    purpose = gr.Dropdown(label="Script goal", choices=PURPOSE_PRESETS, value="Product")
                with gr.Row():
                    suggest_btn = gr.Button("Write starter script", variant="secondary")
                    btn = gr.Button("Generate voice", variant="primary")
                long_btn = gr.Button("Generate long voice", variant="secondary")
                with gr.Accordion("AI script assistant", open=False):
                    ai_brief = gr.Textbox(label="Brief", placeholder="e.g. premium candle reel, emotional but elegant", lines=2, max_lines=3)
                    openrouter_key = gr.Textbox(label="OpenRouter API key", type="password", placeholder="sk-or-...")
                    with gr.Row():
                        openrouter_model = gr.Dropdown(label="OpenRouter model", choices=OPENROUTER_DEFAULT_MODELS, value=OPENROUTER_DEFAULT_MODELS[0], scale=5)
                        fetch_models = gr.Button("Fetch", variant="secondary", scale=1, elem_classes=["compact-button"])
                    ai_suggest_btn = gr.Button("Write with AI", variant="secondary")
                with gr.Accordion("Fine tuning", open=False):
                    with gr.Row():
                        exaggeration = gr.Slider(0.25, 2.0, value=initial_expression, step=0.05, label="Expression")
                        cfg_weight = gr.Slider(0.0, 1.0, value=initial_stability, step=0.05, label="Stability")
                    seed = gr.Number(value=initial_seed, precision=0, label="Seed")
                    chunk_preset = gr.Dropdown(label="Long chunk size", choices=list(LONG_CHUNK_PRESETS), value="Short chunks")
            with gr.Group(elem_classes=["studio-panel", "review-panel"]):
                gr.Markdown("## Voice output\nListen to the generated voice and choose the track for the reel build.")
                audio = gr.Audio(label="Latest generated voice", type="filepath")
                with gr.Row():
                    existing_outputs = gr.Dropdown(label="Voice track for reel", choices=output_choices(), value=None, scale=5)
                    refresh_outputs = gr.Button("Refresh", variant="secondary", scale=1, elem_classes=["compact-button"])
                load_output = gr.Button("Play selected voice", variant="secondary")
                status = gr.Textbox(label="Voice engine status", lines=5, elem_classes=["mono-note"], value=f"Ready. Voice source: {initial_voice_label}. Mood: {initial_target_mood}." if initial_ref else "Add a voice source to begin.")
    with gr.Row(elem_classes=["pipeline-shell"]):
        with gr.Column(scale=6):
            with gr.Group(elem_classes=["studio-panel", "caption-panel"]):
                gr.Markdown("## Captions\nPrepare readable captions for Reels. Backend alignment will use the final voice duration later.")
                caption_enabled = gr.Checkbox(label="Add captions", value=True)
                with gr.Row():
                    caption_style = gr.Dropdown(label="Caption style", choices=["Clean studio", "Bold creator", "Luxury serif", "High contrast boxed"], value="Clean studio")
                    caption_position = gr.Dropdown(label="Caption position", choices=["Lower third", "Center emphasis", "Top safe area"], value="Lower third")
                caption_preview = gr.Textbox(label="Caption preview text", lines=2, max_lines=3, placeholder="Handcrafted soy candles for a warmer, more elegant glow.")
            with gr.Group(elem_classes=["studio-panel", "export-panel"]):
                gr.Markdown("## Export settings\nThese settings are ready for the FFmpeg/MoviePy renderer once the backend is wired.")
                with gr.Row():
                    export_format = gr.Dropdown(label="Canvas", choices=["1080x1920 Instagram Reel", "1080x1350 Feed portrait", "1920x1080 Landscape"], value="1080x1920 Instagram Reel")
                    fps = gr.Number(label="FPS", value=30, precision=0)
                output_name = gr.Textbox(label="Output file name", value="rachna-candle-reel", lines=1, max_lines=1)
                render_plan_btn = gr.Button("Prepare reel build", variant="primary")
        with gr.Column(scale=4):
            with gr.Group(elem_classes=["studio-panel", "preview-panel"]):
                gr.Markdown("## Reel preview\nThe video renderer will show the final MP4 here. For now this previews the production checklist.")
                gr.HTML('<div class="phone-preview"><div><strong>1080 x 1920 Reel Preview</strong><br><br>Media scenes, cloned voice, captions, and export status will appear here after FFmpeg/MoviePy wiring.</div></div>')
                reel_status = gr.Textbox(label="Reel build status", lines=9, elem_classes=["mono-note"], value="Waiting for media, voice track, captions, and export settings.")

    mood.change(mood_changed, [mood, custom_mood], [custom_mood, exaggeration, cfg_weight, seed, status])
    mood.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    custom_mood.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    duration.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    purpose.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    scene_pacing.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    caption_style.change(mood_monitor_html, [mood, custom_mood, duration, purpose, scene_pacing, caption_style], mood_monitor)
    voice_owner_select.change(owner_changed, voice_owner_select, [saved_ref, mood, custom_mood, exaggeration, cfg_weight, seed, status])
    refresh_refs.click(lambda owner: gr.update(choices=reference_choices(owner), value=None), voice_owner_select, saved_ref)
    refresh_generated_ref.click(lambda: gr.update(choices=output_choices(), value=None), outputs=generated_ref)
    generated_ref.change(generated_reference_changed, [generated_ref, use_generated_ref], status)
    use_generated_ref.change(generated_reference_changed, [generated_ref, use_generated_ref], status)
    saved_ref.change(mood_from_reference, saved_ref, [mood, custom_mood, exaggeration, cfg_weight, seed, status])
    suggest_btn.click(suggest_script, [mood, custom_mood, duration, purpose], text)
    fetch_models.click(fetch_openrouter_models, openrouter_key, [openrouter_model, status])
    ai_suggest_btn.click(ai_suggest_script, [openrouter_key, openrouter_model, ai_brief, mood, custom_mood, duration, purpose], [text, status])
    refresh_outputs.click(lambda: gr.update(choices=output_choices(), value=None), outputs=existing_outputs)
    load_output.click(load_output_audio, existing_outputs, [audio, status])
    btn.click(infer, [saved_ref, ref, generated_ref, use_generated_ref, text, mood, custom_mood, exaggeration, cfg_weight, seed], [audio, status])
    long_btn.click(generate_long_cached, [saved_ref, ref, generated_ref, use_generated_ref, text, long_text, mood, custom_mood, chunk_preset, exaggeration, cfg_weight, seed], [audio, status])
    render_plan_btn.click(prepare_reel_plan, [media_files, existing_outputs, product_brief, reel_template, scene_pacing, caption_enabled, caption_style, caption_position, export_format, fps, output_name], reel_status)
if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1).launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        css=CSS,
        theme=gr.themes.Soft(),
        allowed_paths=[str(OUTPUT_DIR)],
    )
