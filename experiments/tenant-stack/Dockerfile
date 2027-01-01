# Throwaway lab only. Build from the repository root. No production entrypoint.
FROM python:3.13-slim
COPY requirements.txt /requirements.txt
RUN --mount=type=secret,id=ca,required=true PIP_CERT=/run/secrets/ca pip install --disable-pip-version-check --no-cache-dir -r /requirements.txt
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY --chown=10001:10001 src ./
RUN DJANGO_DEBUG=0 DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_hex(32))')" \
    ACCOUNT_RECOVERY_PUBLIC_ORIGIN=https://build.invalid python manage.py collectstatic --noinput --verbosity 0
RUN chmod -R a+rX /app
COPY --chmod=0444 experiments/tenant-stack/runtime.py experiments/tenant-stack/worker.py ./
USER 10001:10001
