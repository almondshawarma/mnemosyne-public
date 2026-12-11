FROM ghcr.io/astral-sh/uv:0.11.1 AS uv

FROM python:3.12-slim-bookworm AS app
COPY --from=uv /uv /bin/
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app
# Tesseract reads the labels drawn into a slide's pictures, for figure cards (figures.py, docs/figures-plan.md).
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
# Piper voices for language cards' audio (config/speech.yaml, speak/tts.py), pinned to a revision of rhasspy/piper-voices.
ARG PIPER_VOICES=https://huggingface.co/rhasspy/piper-voices/resolve/b4e358ffcb232591bf73a540e70f7de528e4174a
ADD ${PIPER_VOICES}/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx \
    ${PIPER_VOICES}/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx.json /opt/voices/
# ADD leaves remote files 600 (root only); the api runs as 1000.
RUN chmod 755 /opt/voices && chmod 644 /opt/voices/*
COPY src ./src
COPY config ./config
COPY desktop/notetypes ./desktop/notetypes
COPY data ./data
# The pipeline's prompt imports the canon and the golden set from the skill (CLAUDE.md: never duplicated).
COPY .claude/skills/mnemosyne-cards ./.claude/skills/mnemosyne-cards
RUN uv sync --frozen --no-dev --no-cache
# /cache holds the books' full-text index, and /ledger the database in compose.solo.yaml (named volumes, which take
# this owner when Docker creates them).
RUN mkdir -p /cache /ledger && chown 1000:1000 /cache /ledger
# 1000:1000 owns the Helios Ledger on the Obelisk.
USER 1000:1000
EXPOSE 8110
HEALTHCHECK --interval=60s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8110/health', timeout=4)"]
CMD ["mnemosyne", "serve"]

# Integration tests against the test sync user only. Adds the anki library to seed and inspect the
# test collection; the service image above never opens a collection itself.
FROM app AS integration
USER root
RUN uv pip install --python /opt/venv/bin/python --no-cache "anki>=26.9,<27"
COPY scripts/integration_p2.py ./scripts/integration_p2.py
COPY scripts/anki_apply.py ./scripts/anki_apply.py
USER 1000:1000
CMD ["python", "scripts/integration_p2.py"]
