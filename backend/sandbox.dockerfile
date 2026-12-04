# ==============================================================================
# SANDBOX SERVICE IMAGE (Z5, ADR-062): runs the agent's code for ÆHub in
# Docker. Only this container gets the Docker socket; the backend asks it over
# the internal sandbox network. It holds the Docker client, pydantic and two
# files of the backend: nothing else of ÆHub, no keys, no database.
# ==============================================================================
FROM docker:29.10.1-cli AS docker-cli

FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
RUN pip install pydantic==2.14.4

WORKDIR /srv
COPY app/workers/sandbox.py app/workers/sandbox_service.py /srv/app/workers/

EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8090/health', timeout=4)" || exit 1
CMD ["python", "-m", "app.workers.sandbox_service"]
