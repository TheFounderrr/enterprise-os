FROM python:3.12.16-alpine3.23@sha256:9a7b46da82fe49a9118e0aa7e35ac3b831aa53ad4f4ebf3e16654732bc958a62 AS python-base

# Pin the Alpine v3.23 security fixes in the shared build and runtime base.
RUN apk add --no-cache krb5-libs=1.22.4-r0 \
    busybox=1.37.0-r34 busybox-binsh=1.37.0-r34 ssl_client=1.37.0-r34 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 sqlite-libs=3.54.1-r1

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

FROM python-base AS dependencies
WORKDIR /build
COPY requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && /opt/venv/bin/python -m pip check \
    && /opt/venv/bin/python -m pip uninstall --yes pip

FROM python-base AS runtime
RUN python -m pip uninstall --yes pip \
    && addgroup -S -g 10001 enterprise \
    && adduser -S -D -H -u 10001 -G enterprise enterprise
COPY --from=dependencies /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN python -c "import ssl, argon2, greenlet; from PIL import Image; from psycopg import pq; assert pq.__impl__ == 'binary'; assert ssl.get_default_verify_paths().cafile"
WORKDIR /app
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

USER enterprise
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
