FROM python:3.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_CONSTRAINT=/tmp/pip-constraints.txt

RUN printf 'Cython<3\n' > /tmp/pip-constraints.txt

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       git wget curl unzip ffmpeg build-essential pkg-config ca-certificates \
       libsndfile1 libsndfile1-dev python3-dev \
       libavformat-dev libavcodec-dev libavdevice-dev libavutil-dev libavfilter-dev libswscale-dev libswresample-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --upgrade pip setuptools wheel "Cython<3" \
    && pip install --index-url https://download.pytorch.org/whl/cpu torch torchaudio \
    && pip install git+https://github.com/myshell-ai/OpenVoice.git \
    && pip install git+https://github.com/myshell-ai/MeloTTS.git \
    && pip install gradio soundfile \
    && python -m unidic download

WORKDIR /workspace/app
CMD ["python", "web_app.py"]
