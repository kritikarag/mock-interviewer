# The Mock Interviewer website with every language's toolchain. Build from the repository root:
#   docker build -f web/Dockerfile -t mock-interviewer-web .

# 1. The page (CodeMirror editor, Markdown) bundled into static files.
FROM node:22-bookworm-slim AS page
WORKDIR /src/frontend
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/frontend/ ./
RUN node build.mjs

# 2. Toolchains copied from their official images.
FROM golang:1.24-bookworm AS go
FROM rust:1-slim-bookworm AS rust
FROM node:22-bookworm-slim AS node

# 3. The server.
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv build-essential cmake openjdk-17-jdk-headless maven ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/venv && userdel -r ubuntu
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=go /usr/local/go /usr/local/go
COPY --from=rust /usr/local/cargo /usr/local/cargo
COPY --from=rust /usr/local/rustup /usr/local/rustup
ENV PATH=/opt/venv/bin:/usr/local/go/bin:/usr/local/cargo/bin:$PATH \
    RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/home/app/.cargo \
    PYTHONPATH=/app/core:/app/web/server PYTHONUNBUFFERED=1 \
    MI_DATA_DIR=/data PORT=8080

RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn[standard]>=0.30" "anthropic>=0.40" "openai>=1.50"
# Interview code runs as this user, never as root.
RUN useradd --create-home --uid 1000 app && mkdir -p /data && chown app:app /data
COPY core /app/core
COPY web/server /app/web/server
COPY web/check_toolchains.py /app/web/check_toolchains.py
COPY --from=page /src/server/mockweb/static /app/web/server/mockweb/static
COPY web/entrypoint.sh /entrypoint.sh

# Checks all 7 languages and fills the caches (Maven's JUnit download, Go and Cargo builds) as the app user.
USER app
RUN python /app/web/check_toolchains.py
USER root

EXPOSE 8080
ENTRYPOINT ["/entrypoint.sh"]
