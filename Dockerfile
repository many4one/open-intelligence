# Open Intelligence application image (linux/amd64; also builds for arm64).
# Dependencies come from uv.lock. No secrets or data are baked into the image;
# originals live in the mounted /data volume.

FROM ghcr.io/astral-sh/uv:0.12.19 AS uv

FROM python:3.12.14-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv

ENV UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md .python-version ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable && rm -rf /root/.cache /app/src

# Unprivileged runtime user. On the host, the mounted data directory must be
# writable by this UID (or run with --user / OI_UID, see compose.yaml).
RUN useradd --system --uid 10001 --home-dir /data --shell /usr/sbin/nologin oi \
    && mkdir -p /data && chown oi:oi /data
USER oi

ENV PATH=/opt/venv/bin:$PATH \
    OI_STORE=/data/store
VOLUME ["/data"]
# No EXPOSE: the application opens no network port.
ENTRYPOINT ["open-intelligence"]
CMD ["--version"]
