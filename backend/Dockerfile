FROM openpolicyagent/opa:1.23.2-static AS opa

FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY backend/pyproject.toml .
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > /tmp/deps.txt \
 && pip install -r /tmp/deps.txt \
 && python -c "from fastembed import TextEmbedding as T; T('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')" \
 && chmod -R a+rX /opt/models
COPY --from=opa /opa /usr/local/bin/opa
# Policies may not reach the network or read the server's own settings.
RUN opa capabilities --current | python -c "import json,sys; c=json.load(sys.stdin); no={'http.send','net.lookup_ip_addr','opa.runtime'}; c['builtins']=[b for b in c['builtins'] if b['name'] not in no]; c['allow_net']=[]; json.dump(c, open('/opt/capabilities.json','w'))"
COPY backend/src ./src
RUN pip install --no-deps "hatchling" pathspec pluggy trove-classifiers packaging && pip install --no-deps --no-build-isolation .
COPY backend/alembic.ini .
COPY backend/migrations ./migrations
COPY policies ./policies
COPY knowledge ./knowledge
COPY infra/keys/generate.py ./generate_keys.py
RUN useradd --uid 10001 --no-create-home app && mkdir /bundles && chown app /bundles

FROM base AS test
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['dependency-groups']['dev']))" > /tmp/dev.txt && pip install -r /tmp/dev.txt
COPY backend/tests ./tests
COPY evals ./evals
ENV HOME=/tmp
USER app

FROM base AS runtime
# A running service never installs packages.
RUN pip uninstall -y pip
USER app
CMD ["uvicorn", "iam_architect.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
