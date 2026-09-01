from __future__ import annotations


MOOD_PRESETS = {
    "neutral": {
        "label": "Neutral clone",
        "detail": "Balanced delivery for general narration.",
        "params": {"temperature": 0.8, "exaggeration": 0.5, "cfg_weight": 0.5, "speed": 1.0},
    },
    "warm": {
        "label": "Warm and trustworthy",
        "detail": "Softer delivery for explainers, testimonials, and personal reels.",
        "params": {"temperature": 0.75, "exaggeration": 0.45, "cfg_weight": 0.55, "speed": 0.95},
    },
    "energetic": {
        "label": "Energetic reel",
        "detail": "Brighter pacing for hooks, launches, and short social edits.",
        "params": {"temperature": 0.9, "exaggeration": 0.65, "cfg_weight": 0.45, "speed": 1.08},
    },
    "calm": {
        "label": "Calm explainer",
        "detail": "Steady tone for tutorials, walkthroughs, and educational narration.",
        "params": {"temperature": 0.68, "exaggeration": 0.35, "cfg_weight": 0.65, "speed": 0.92},
    },
    "story": {
        "label": "Storytelling",
        "detail": "More expressive phrasing for narrative or emotional scripts.",
        "params": {"temperature": 0.88, "exaggeration": 0.75, "cfg_weight": 0.45, "speed": 0.98},
    },
    "urgent": {
        "label": "Urgent hook",
        "detail": "Sharper delivery for calls to action and deadline-driven posts.",
        "params": {"temperature": 0.95, "exaggeration": 0.7, "cfg_weight": 0.4, "speed": 1.12},
    },
}


def resolve_mood(name: str) -> tuple[str, dict]:
    key = name if name in MOOD_PRESETS else "neutral"
    return key, dict(MOOD_PRESETS[key]["params"])


def describe_moods() -> dict:
    return {
        "default": "neutral",
        "moods": [
            {"name": name, "label": preset["label"], "detail": preset["detail"], "params": preset["params"]}
            for name, preset in MOOD_PRESETS.items()
        ],
    }
