from __future__ import annotations

import wave
from pathlib import Path


def write_mono_float_wav(path: Path, sample_rate: int, audio: object) -> Path:
    values = _to_float_list(audio)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for value in values:
            clipped = max(-1.0, min(1.0, float(value)))
            frames.extend(int(clipped * 32767).to_bytes(2, "little", signed=True))
        wav.writeframes(bytes(frames))
    return path


def stitch_wavs(paths: list[Path], output_path: Path, silence_ms: int = 160) -> Path:
    if not paths:
        raise ValueError("no audio chunks were produced")

    with wave.open(str(paths[0]), "rb") as first:
        params = first.getparams()
        silence = b"\x00" * int(params.framerate * params.sampwidth * params.nchannels * silence_ms / 1000)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as out:
        out.setparams(params)
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as chunk:
                if chunk.getparams()[:3] != params[:3]:
                    raise ValueError(f"wav format mismatch in {path}")
                out.writeframes(chunk.readframes(chunk.getnframes()))
            if index < len(paths) - 1:
                out.writeframes(silence)
    return output_path


def _to_float_list(audio: object) -> list[float]:
    if hasattr(audio, "detach"):
        audio = audio.detach()
    if hasattr(audio, "cpu"):
        audio = audio.cpu()
    if hasattr(audio, "numpy"):
        audio = audio.numpy()
    if hasattr(audio, "reshape"):
        audio = audio.reshape(-1)
    if hasattr(audio, "tolist"):
        return list(audio.tolist())
    return list(audio)  # type: ignore[arg-type]
