# Environment for pallets/click at 8.5.1 (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1).
# Only the base commit is fetched, so no later upstream history is present.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

ARG REPO_URL=https://github.com/pallets/click.git
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

RUN git init -q /app \
    && cd /app \
    && git remote add origin "$REPO_URL" \
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT" \
    && git config --global --add safe.directory /app \
    && git config --global user.email "task@example.invalid" \
    && git config --global user.name "task"

WORKDIR /app

RUN pip install --no-cache-dir -e . pytest==8.4.1
