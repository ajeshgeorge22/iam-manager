FROM ghcr.io/spiffe/spire-server:1.16.1 AS spire

FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONWARNINGS=ignore::DeprecationWarning PYTHONPATH=/app/src
WORKDIR /app
COPY lab/requirements.txt .
RUN pip install -r requirements.txt && useradd --uid 10001 --no-create-home app
COPY lab/src ./src

# Only this image contains the SPIRE administration tool.
FROM base AS setup
COPY --from=spire /opt/spire/bin/spire-server /usr/local/bin/spire-server

FROM base AS runtime
RUN pip uninstall -y pip
USER app
