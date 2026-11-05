# Reference extraction environment of phase B: the same distribution and poppler version (24.02)
# as the GitHub runner of the dry run, so that the page texts match owner-run/page-text-sha256.json.
# BASE: another registry with the same Ubuntu 24.04 image if Docker Hub limits pulls,
# e.g. --build-arg BASE=public.ecr.aws/ubuntu/ubuntu:24.04 (OI_PHASE_B_BASE in owner_run.sh)
ARG BASE=ubuntu:24.04
FROM ${BASE}
RUN apt-get update \
 && apt-get install -y --no-install-recommends poppler-utils ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /uvx /usr/local/bin/
ENV UV_LINK_MODE=copy UV_CACHE_DIR=/work/.uv-cache UV_PYTHON_INSTALL_DIR=/work/.uv-python
WORKDIR /work/src
