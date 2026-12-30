FROM ghcr.io/spiffe/spire-server:1.16.1@sha256:8b10b89e4bde50ffb6ea9c0881e0a9de43d44cbfab597ef438c864801a2bafff AS spire

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONWARNINGS=ignore::DeprecationWarning PYTHONPATH=/app/src
WORKDIR /app
COPY lab/requirements.lock .
RUN pip install --require-hashes -r requirements.lock && useradd --uid 10001 --no-create-home app
COPY lab/src ./src

# Only this image contains the SPIRE administration tool.
FROM base AS setup
COPY --from=spire /opt/spire/bin/spire-server /usr/local/bin/spire-server

FROM base AS runtime
RUN pip uninstall -y pip
USER app
