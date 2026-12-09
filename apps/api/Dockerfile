# Aliquot API image. Same Python as laptop and CI (STACK.md: python:3.13-slim).
# Build from apps/api:  docker build -t aliquot-api .
FROM python:3.13-slim

# uv binary, pinned to the same version as the laptop and CI.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# 1) Dependencies only. This layer is cached until uv.lock changes,
#    so code-only changes rebuild in seconds.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

# System libraries for WeasyPrint, which makes the PDF reports (decision 041): Pango
# lays out text, HarfBuzz shapes it, DejaVu is the fallback font for any character
# our own fonts (shipped in app/modules/delivery/fonts) lack.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# 2) Application code, and how it starts (start.sh: API, plus the worker on staging).
COPY app ./app
COPY start.sh ./start.sh

ENV PATH="/app/.venv/bin:$PATH"
# Fontconfig (used by the PDF engine) keeps a font cache; the app user has no home.
ENV XDG_CACHE_HOME=/tmp/.cache

# Never run as root inside the container.
RUN useradd --system --no-create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# Render sets $PORT; default 8000 locally. start.sh also runs the worker on staging.
CMD ["sh", "/app/start.sh"]
