from __future__ import annotations

import importlib.metadata
from pathlib import Path

from reel_studio.audio import write_mono_float_wav
from reel_studio.engines.options import supported_kwargs


class PocketEngine:
    name = "pocket"
    label = "Pocket TTS - fast CPU"

    def __init__(self) -> None:
        self._model = None
        self._error = ""

    def is_available(self) -> bool:
        try:
            importlib.metadata.version("pocket-tts")
            return True
        except importlib.metadata.PackageNotFoundError:
            self._error = "package not found"
            return False

    def unavailable_reason(self) -> str:
        return f"Pocket TTS is not available. Install with `pip install pocket-tts`. Detail: {self._error or 'module not found'}"

    def load_voice(self, reference_audio: Path) -> object:
        model = self._load_model()
        return model.get_state_for_audio_prompt(str(reference_audio))

    def generate_chunk(self, text: str, voice: object, output_path: Path, options: dict) -> Path:
        model = self._load_model()
        audio = model.generate_audio(voice, text, **supported_kwargs(model.generate_audio, options))
        return write_mono_float_wav(output_path, model.sample_rate, audio)

    def _load_model(self) -> object:
        if self._model is None:
            from pocket_tts import TTSModel

            self._model = TTSModel.load_model()
        return self._model
