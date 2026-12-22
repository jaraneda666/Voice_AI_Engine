# syntax=docker/dockerfile:1.4
# ==============================================================================
# AI API Gateway Microservice - Multi-stage Dockerfile
# Hardened according to CIS Docker Benchmark v1.6.0
# Target: Python 3.12 + FastAPI Internal Orchestrator
# ==============================================================================

# Refresh digest with: docker buildx imagetools inspect python:3.12-slim-bookworm
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# ------------------------------------------------------------------------------
# Stage 1: Build Dependencies
# ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

COPY gateway-service/requirements.txt .
RUN pip install --no-cache-dir --retries 5 --timeout 60 \
    --index-url https://pypi.org/simple \
    -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Runtime Image (Hardened & Rootless)
# ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runner

# CIS Benchmark: Strip SUID/SGID binaries, create non-root user (10001:10001), and prepare directories
RUN (find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true) && \
    groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /sbin/nologin -d /app appuser && \
    mkdir -p /app && \
    chown -R 10001:10001 /app && \
    chmod 1777 /tmp

# Copy virtual environment from builder stage
COPY --from=builder --chown=10001:10001 /opt/venv /opt/venv

WORKDIR /app

# Copy application core logic
COPY --chown=10001:10001 core/ /app/core/

# Environment configuration for internal service routing
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH="/app" \
    WHISPER_URL="http://whisper-service:8000" \
    OLLAMA_URL="http://ollama-service:11434" \
    RAG_URL="http://rag-service:8090"

USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health').read()" || exit 1

CMD ["uvicorn", "core.engine_api:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2"]
