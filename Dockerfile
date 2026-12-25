FROM python:3.13-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

FROM python:3.13-slim

ARG APP_VERSION=development
ARG APP_REVISION=unknown
ARG APP_BUILD_DATE=unknown
ARG APP_CHANGE="Unbekannter Build"
ARG APP_CHANGELOG="[]"
ARG MIGRATION_MANIFEST="{}"

LABEL org.opencontainers.image.title="CampTower" \
      org.opencontainers.image.source="https://github.com/Camptower/camptower" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${APP_REVISION}" \
      org.opencontainers.image.created="${APP_BUILD_DATE}" \
      io.camptower.migrations="${MIGRATION_MANIFEST}" \
      io.camptower.change="${APP_CHANGE}" \
      io.camptower.changelog="${APP_CHANGELOG}"

ENV PATH="/opt/venv/bin:$PATH" \
    DJANGO_DEBUG=0 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_VERSION="${APP_VERSION}" \
    APP_REVISION="${APP_REVISION}" \
    APP_BUILD_DATE="${APP_BUILD_DATE}" \
    APP_CHANGE="${APP_CHANGE}" \
    APP_CHANGELOG="${APP_CHANGELOG}"

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app app

COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY --chown=app:app src ./src
COPY scripts/build_migration_manifest.py ./scripts/build_migration_manifest.py
COPY --chown=app:app docker/app-entrypoint.sh /usr/local/bin/app-entrypoint
COPY docker/check-image-revision.sh /usr/local/bin/check-image-revision

RUN DJANGO_DEBUG=1 python scripts/build_migration_manifest.py --verify-label "$MIGRATION_MANIFEST" \
    && chmod 0755 /usr/local/bin/app-entrypoint \
    && chmod 0555 /usr/local/bin/check-image-revision \
    && mkdir -p /usr/local/share \
    && printf '%s\n' "$APP_REVISION" > /usr/local/share/camptower-revision \
    && chmod 0444 /usr/local/share/camptower-revision \
    && mkdir -p /app/src/media /app/src/staticfiles \
    && chown -R app:app /app

USER app
WORKDIR /app/src

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/app-entrypoint"]
CMD ["gunicorn", "config.wsgi:application", "--config", "python:config.gunicorn_config", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "2", "--timeout", "60", "--access-logfile", "-", "--access-logformat", "%(h)s %(l)s %(u)s %(t)s \"%(r)s\" %(s)s %(b)s \"%(f)s\""]

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=3)"
