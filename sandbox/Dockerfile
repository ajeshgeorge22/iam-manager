FROM docker:29-cli@sha256:cc8dfc3346c62e18fef4a763004e6a4a09edbe23c2796b5a531bc416fea27439 AS docker

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
WORKDIR /app
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY sandbox/requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock && pip uninstall -y pip
COPY backend/src/iam_architect/serve.py sandbox/runner.py ./
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "serve.py", "runner:app"]

# For a cluster. It has no Docker client and runs without root.
FROM base AS kubernetes
COPY sandbox/kube.py .
ENV SANDBOX_BACKEND=kubernetes
USER 10001

# For one machine.
FROM base AS local
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY sandbox/dockerd.py .
