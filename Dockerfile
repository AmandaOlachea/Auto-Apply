FROM python:3.12-slim-bookworm AS core
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/autoapply
COPY requirements.lock .
RUN pip install --disable-pip-version-check -r requirements.lock && useradd --uid 10001 --create-home runner && mkdir -p /data /portal && chown runner:runner /data /portal
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini .
COPY scripts ./scripts
USER runner
CMD ["python","-m","uvicorn","app.api:api","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM core AS browser
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && python -m playwright install --with-deps chromium && chmod -R a+rX /opt/browsers && rm -rf /var/lib/apt/lists/*
USER runner
CMD ["python","-m","app.worker"]

