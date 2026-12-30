FROM openpolicyagent/opa:1.23.3-static@sha256:897ef5d4b6620fdefbf24cc2bcb82d1fddc66d0f89235f4ca723710b722323a2 AS opa

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml backend/requirements.lock ./
RUN pip install --require-hashes -r requirements.lock \
 && python -c "from fastembed import TextEmbedding as T; T('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')" \
 && chmod -R a+rX /opt/models
COPY --from=opa /opa /usr/local/bin/opa
# Policies may not reach the network or read the server's own settings.
RUN opa capabilities --current | python -c "import json,sys; c=json.load(sys.stdin); no={'http.send','net.lookup_ip_addr','opa.runtime'}; c['builtins']=[b for b in c['builtins'] if b['name'] not in no]; c['allow_net']=[]; json.dump(c, open('/opt/capabilities.json','w'))"
COPY backend/src ./src
RUN pip install --no-deps hatchling==1.33.0 pathspec==1.1.1 pluggy==1.7.0 trove-classifiers==2026.9.21.13 tomlkit==0.15.3 && pip install --no-deps --no-build-isolation .
COPY backend/alembic.ini .
COPY backend/migrations ./migrations
COPY policies ./policies
COPY knowledge ./knowledge
COPY infra/keys/generate.py ./generate_keys.py
RUN useradd --uid 10001 --no-create-home app && mkdir /bundles /anchors && chown app /bundles /anchors

FROM base AS test
COPY backend/requirements-dev.lock .
RUN pip install --require-hashes -r requirements-dev.lock
COPY backend/tests ./tests
COPY evals ./evals
ENV HOME=/tmp
USER app

FROM base AS runtime
# A running service never installs packages.
RUN pip uninstall -y pip
USER 10001
CMD ["python", "-m", "iam_architect.serve", "iam_architect.api.main:app"]
