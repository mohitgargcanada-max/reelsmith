from __future__ import annotations

from pathlib import Path
from typing import Protocol


class VoiceEngine(Protocol):
    name: str
    label: str

    def is_available(self) -> bool:
        ...

    def unavailable_reason(self) -> str:
        ...

    def load_voice(self, reference_audio: Path) -> object:
        ...

    def generate_chunk(self, text: str, voice: object, output_path: Path, options: dict) -> Path:
        ...
