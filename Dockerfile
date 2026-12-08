# RepoRecall hosted server: `reporecall serve` on $PORT (Cloud Run sets PORT=8080).
# One origin serves the MCP endpoint, the OAuth sign-in page and the web viewer.
# Python 3.11 + git (ingest) + Node 22 + mermaid-cli with Debian's Chromium (diagrams).
# Supabase settings come from the environment at runtime; nothing secret is baked in.

FROM node:22-bookworm-slim AS node

# The web viewer. Its Supabase URL and publishable key are served at runtime (/api/app-config).
FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui ./
# Bundle only: the typecheck (which includes tests against tests/fixtures) runs in `npm run build`.
RUN npx vite build

FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PUPPETEER_SKIP_DOWNLOAD=1 \
    REPORECALL_PUPPETEER_CONFIG=/app/docker/puppeteer.json \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    REPORECALL_UI_DIST=/app/ui-dist \
    PORT=7860

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates chromium fonts-liberation fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/*

# Node from the official image (no curl | bash), then mermaid-cli using the system Chromium.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && npm install -g @mermaid-js/mermaid-cli@12 \
 && npm cache clean --force

COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY docker ./docker
RUN uv sync --frozen --no-dev
COPY --from=ui /ui/dist ./ui-dist

# Non-root, uid 1000 (required by Hugging Face Spaces). Temporary clones go to /tmp.
RUN useradd --create-home --uid 1000 app
USER app
ENV PATH=/app/.venv/bin:$PATH HOME=/home/app

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz',timeout=4)"
CMD ["sh", "-c", "exec reporecall serve --host 0.0.0.0 --port \"$PORT\""]
