# Anki's own sync server, from the `anki` package on PyPI (https://docs.ankiweb.net/sync-server.html), for
# compose.solo.yaml. Keep ANKI_VERSION at or above the newest Anki app that syncs to it.
FROM python:3.12-slim-bookworm
ARG ANKI_VERSION=26.11
RUN pip install --no-cache-dir "anki==${ANKI_VERSION}" \
    && useradd --uid 10002 --create-home anki-sync \
    && mkdir /data && chown anki-sync:anki-sync /data
ENV SYNC_BASE=/data SYNC_HOST=0.0.0.0 SYNC_PORT=8080 PYTHONUNBUFFERED=1
USER anki-sync
VOLUME ["/data"]
EXPOSE 8080
CMD ["sh", "-c", "SYNC_USER1=\"$ANKI_SYNC_USERNAME:$(cat /run/secrets/anki_sync_password)\" exec python -m anki.syncserver"]
