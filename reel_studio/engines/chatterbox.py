from __future__ import annotations

import importlib.metadata
from pathlib import Path

from reel_studio.audio import write_mono_float_wav
from reel_studio.engines.options import supported_kwargs


class ChatterboxEngine:
    name = "chatterbox"
    label = "Chatterbox - fallback quality"

    def __init__(self) -> None:
        self._model = None
        self._error = ""

    def is_available(self) -> bool:
        try:
            importlib.metadata.version("chatterbox-tts")
            return True
        except importlib.metadata.PackageNotFoundError:
            self._error = "package not found"
            return False

    def unavailable_reason(self) -> str:
        return (
            "Chatterbox is not available in this environment. Install a compatible Chatterbox package/repo, "
            f"then update `reel_studio/engines/chatterbox.py` if its Python API differs. Detail: {self._error or 'module not found'}"
        )

    def load_voice(self, reference_audio: Path) -> object:
        return reference_audio

    def generate_chunk(self, text: str, voice: object, output_path: Path, options: dict) -> Path:
        model = self._load_model()
        kwargs = {"audio_prompt_path": str(voice), **supported_kwargs(model.generate, options)}
        audio = model.generate(text, **kwargs)
        sample_rate = getattr(model, "sr", getattr(model, "sample_rate", 24000))
        return write_mono_float_wav(output_path, sample_rate, audio)

    def _load_model(self) -> object:
        if self._model is None:
            from chatterbox.tts import ChatterboxTTS

            self._model = ChatterboxTTS.from_pretrained(device="cpu")
        return self._model
