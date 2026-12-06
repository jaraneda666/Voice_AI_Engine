# syntax=docker/dockerfile:1.4
# ==============================================================================
# Ollama LLM Service - CPU-Only Multi-Stage Hardened Dockerfile
# Hardened according to CIS Docker Benchmark
# Target: CPU-only (strips CUDA/Vulkan GPU libraries), non-root (10001:10001)
# ==============================================================================

# Refresh digests with:
#   docker buildx imagetools inspect ollama/ollama:latest
#   docker buildx imagetools inspect ubuntu:24.04
ARG OLLAMA_IMAGE=ollama/ollama:latest@sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4
ARG UBUNTU_IMAGE=ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391

# ------------------------------------------------------------------------------
# Stage 1: Extract CPU-only Ollama binary and shared libraries (no CUDA/Vulkan)
# ------------------------------------------------------------------------------
FROM ${OLLAMA_IMAGE} AS ollama-src

RUN mkdir -p /ollama-cpu/bin /ollama-cpu/lib/ollama && \
    cp -a /usr/bin/ollama /ollama-cpu/bin/ollama && \
    find /usr/lib/ollama -maxdepth 1 \( -type f -o -type l \) -exec cp -a {} /ollama-cpu/lib/ollama/ \;

# ------------------------------------------------------------------------------
# Stage 2: Minimal CPU Runtime Image (Ubuntu 24.04 ABI match, rootless)
# ------------------------------------------------------------------------------
FROM ${UBUNTU_IMAGE} AS runner

# Install minimal runtime deps (HTTPS certs + C++ runtime), create non-root user (10001), strip SUID/SGID
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        libstdc++6 && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/* && \
    useradd -u 10001 -U -d /home/ollama -s /bin/bash ollama && \
    mkdir -p /home/ollama/.ollama /prompts && \
    chown -R 10001:10001 /home/ollama /prompts && \
    (find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true)

# Copy CPU-only Ollama binary and runtime libraries
COPY --from=ollama-src /ollama-cpu/bin/ollama /usr/bin/ollama
COPY --from=ollama-src /ollama-cpu/lib/ollama/ /usr/lib/ollama/

# Copy entrypoint (executable) and clinical prompts
COPY --chown=10001:10001 --chmod=0755 entrypoint.sh /entrypoint.sh
COPY --chown=10001:10001 prompts/ /prompts/

# Environment configuration for non-root home, models, and CPU-only execution
ENV HOME=/home/ollama \
    OLLAMA_MODELS=/home/ollama/.ollama/models \
    OLLAMA_HOST=0.0.0.0:11434 \
    OLLAMA_NUM_GPU=0

# CIS Benchmark: Run as non-root user
USER 10001:10001
WORKDIR /home/ollama

EXPOSE 11434

HEALTHCHECK --interval=25s --timeout=10s --start-period=60s --retries=5 \
    CMD ollama list > /dev/null 2>&1 || exit 1

ENTRYPOINT ["/entrypoint.sh"]
