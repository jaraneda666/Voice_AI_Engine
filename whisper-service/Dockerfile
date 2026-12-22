# syntax=docker/dockerfile:1.4
# ==============================================================================
# Whisper Transcription Microservice - Multi-stage Dockerfile
# Hardened according to CIS Docker Benchmark
# Target: Python 3.12 + faster-whisper (CTranslate2)
# ==============================================================================

# Refresh digest with: docker buildx imagetools inspect python:3.12-slim-bookworm
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# ------------------------------------------------------------------------------
# Stage 1: Build Dependencies
# ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder

WORKDIR /build

# Install compilation essentials if needed for wheels
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install --no-cache-dir --retries 5 --timeout 60 \
    --index-url https://pypi.org/simple \
    -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Runtime Image (Hardened & Rootless)
# ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runner

# CIS Benchmark: Install only strictly needed runtime tools (ffmpeg for audio)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# CIS Benchmark: Strip SUID/SGID binaries, create non-root user (10001:10001), and prepare directories
RUN (find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true) && \
    groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /sbin/nologin -d /app appuser && \
    mkdir -p /app /tmp/audio_ram /app/.cache /models && \
    chown -R 10001:10001 /app /tmp/audio_ram /app/.cache /models && \
    chmod 1777 /tmp && \
    chmod 1700 /tmp/audio_ram

# Copy virtual environment from builder stage
COPY --from=builder --chown=10001:10001 /opt/venv /opt/venv

WORKDIR /app

# Copy application source code with restricted permissions
COPY --chown=10001:10001 app/ /app/app/

# Environment configuration
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH="/app" \
    HF_HOME="/models" \
    TMPDIR="/tmp" \
    AUDIO_RAM_DIR="/tmp/audio_ram"

# CIS Benchmark: Execute as non-root user
USER 10001:10001

# Expose internal service port
EXPOSE 8000

# Healthcheck validating internal service availability
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()" || exit 1

# Launch FastAPI via uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
