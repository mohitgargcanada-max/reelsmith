from __future__ import annotations

from reel_studio.engines.chatterbox import ChatterboxEngine
from reel_studio.engines.pocket import PocketEngine


class EngineRegistry:
    def __init__(self) -> None:
        self._engines = {
            "pocket": PocketEngine(),
            "chatterbox": ChatterboxEngine(),
        }

    def get(self, name: str):
        if name not in self._engines:
            raise ValueError(f"unknown engine: {name}")
        return self._engines[name]

    def describe(self) -> dict:
        engines = []
        for engine in self._engines.values():
            available = engine.is_available()
            engines.append(
                {
                    "name": engine.name,
                    "label": engine.label,
                    "available": available,
                    "detail": "ready" if available else engine.unavailable_reason(),
                }
            )
        return {"default": "pocket", "engines": engines}
