# MDRS DataHall factory image (architecture.md 14, rules.md 4.6).
#
# Pinned on every axis that can change pixels or answers:
#   - Playwright 1.65.2 in uv.lock == this base image tag (same Chromium build); the tag is also
#     pinned by digest, so a re-pushed tag cannot change the browser.
#   - uv 0.13.7 and Python 3.13.18 (.python-version); dependencies from uv.lock (--locked).
#   - fonts are bundled in src/mdrs/render/assets/fonts (no system fonts are used).
# Compare image hashes only inside this image (rules.md 4.7).
#
#   docker build -t mdrs-factory .
#   docker run --rm -v "$PWD/out:/app/out" mdrs-factory generate --seeds 0-1 --out out/demo
#   docker run --rm --env-file .env -v "$PWD/out:/app/out" mdrs-factory fresh --seed 4242
#
# Keys are never baked into the image: pass them at run time with --env-file .env or -e.
FROM mcr.microsoft.com/playwright/python:v1.65.2-noble@sha256:38dd67fc654b56b3cba611e4c8eb71cd33750e1cd29eea2a5dc00b484817a75f

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /usr/local/bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    MDRS_DOCKER_IMAGE=mdrs-factory \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_NO_CACHE=1

WORKDIR /app

# Locked dependencies first, so a code change does not reinstall them.
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --locked --no-install-project --no-group api

COPY src ./src
COPY configs ./configs
COPY tests ./tests
COPY scripts ./scripts
COPY samples ./samples
RUN uv sync --locked --no-group api \
    && python -c "import mdrs, vtf, playwright; print('mdrs', mdrs.__version__)" \
    && tesseract --version | head -1

ENTRYPOINT ["mdrs"]
CMD ["--help"]
