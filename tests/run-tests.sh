#!/usr/bin/env bash
set -euo pipefail
ROOT="${VOICE_CLONING_ROOT:-/mnt/c/Users/Mohit/cloning}"
ENV="${CHATTERBOX_ENV:-/root/voice-cloning-envs/chatterbox}"
test -d /mnt/c/Users/Mohit/cloning
source "$ENV/bin/activate"
export HF_HOME="$ROOT/models/chatterbox"
export TRANSFORMERS_CACHE="$ROOT/models/chatterbox"
export HF_HUB_DISABLE_XET=1
cd "$ROOT"
python - <<'PY'
import shutil, torch, torchaudio, importlib.metadata as md
assert shutil.which("ffmpeg")
print("torch", torch.__version__)
print("torchaudio", torchaudio.__version__)
print("cuda", torch.cuda.is_available())
assert torch.cuda.is_available() is False
print("chatterbox", md.version("chatterbox-tts"))
from chatterbox.tts import ChatterboxTTS
print("import-ok", ChatterboxTTS)
PY
ref="${1:-$ROOT/input/wife_reference.wav}"
if [[ -f "$ref" ]]; then
  python "$ROOT/app/test_chatterbox_cpu.py" --reference "$ref" --output "$ROOT/output/chatterbox-test.wav"
  ffprobe -v error -show_format -show_streams "$ROOT/output/chatterbox-test.wav" >/dev/null
  echo "generation-ok $ROOT/output/chatterbox-test.wav"
else
  python "$ROOT/app/test_chatterbox_cpu.py"
  echo "PENDING_REFERENCE_AUDIO $ref"
fi
