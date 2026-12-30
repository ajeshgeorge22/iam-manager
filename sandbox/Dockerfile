FROM docker:29-cli AS docker

FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi==0.170.5 uvicorn==0.58.0 && pip uninstall -y pip
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /app
COPY sandbox/runner.py .
CMD ["uvicorn", "runner:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
