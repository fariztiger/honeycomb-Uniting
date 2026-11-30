# API image. It does NOT contain security tools; those run in their own sandboxed containers (see docker/).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HT_JOBS_DIR=/srv/data/jobs \
    HT_AUDIT_LOG_PATH=/srv/data/audit.jsonl

WORKDIR /srv/app
RUN useradd --system --uid 10001 --home-dir /srv/app --shell /usr/sbin/nologin htapi \
    && mkdir -p /srv/data && chown htapi:htapi /srv/data

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
USER htapi
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
