# ─── Stage 1: Build ───────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY openagent/ openagent/

# Install into an isolated prefix so we can copy cleanly into the runtime stage
RUN pip install --no-cache-dir --prefix=/install .

# ─── Stage 2: Runtime ─────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed package from builder
COPY --from=builder /install /usr/local

WORKDIR /app

COPY scripts/ scripts/

# Non-root user + data directories
RUN useradd -m -u 1000 openagent \
    && mkdir -p data/calls data/logs data/chroma data/insights eval checkpoints \
    && chown -R openagent:openagent /app

USER openagent

# Mount points for config, call data, and eval scenarios
VOLUME ["/app/config", "/app/data", "/app/eval"]

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8080/api/health || exit 1

CMD ["openagent", "serve", "--host", "0.0.0.0", "--port", "8080", "--mode", "both"]
