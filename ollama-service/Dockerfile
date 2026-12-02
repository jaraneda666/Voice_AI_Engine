# syntax=docker/dockerfile:1.4
# ==============================================================================
# Ollama LLM Service - Hardened Dockerfile
# Hardened according to CIS Docker Benchmark
# Target: Non-root execution (10001:10001) with read-only rootfs compatibility
# ==============================================================================

# Refresh digest with: docker buildx imagetools inspect ollama/ollama:latest
ARG OLLAMA_IMAGE=ollama/ollama:latest@sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4

FROM ${OLLAMA_IMAGE}

# CIS Benchmark: Create dedicated non-root user (10001:10001), prepare directories, and strip SUID/SGID binaries
RUN useradd -u 10001 -U -d /home/ollama -s /bin/bash ollama && \
    mkdir -p /home/ollama/.ollama /prompts && \
    chown -R 10001:10001 /home/ollama /prompts && \
    (find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true)

# Copy entrypoint (executable) and clinical prompts
COPY --chown=10001:10001 --chmod=0755 entrypoint.sh /entrypoint.sh
COPY --chown=10001:10001 prompts/ /prompts/

# Environment configuration for non-root home & models
ENV HOME=/home/ollama \
    OLLAMA_MODELS=/home/ollama/.ollama/models \
    OLLAMA_HOST=0.0.0.0:11434

# CIS Benchmark: Run as non-root user
USER 10001:10001
WORKDIR /home/ollama

EXPOSE 11434

HEALTHCHECK --interval=25s --timeout=10s --start-period=60s --retries=5 \
    CMD ollama list > /dev/null 2>&1 || exit 1

ENTRYPOINT ["/entrypoint.sh"]
