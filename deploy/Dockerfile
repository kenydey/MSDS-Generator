FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ghostscript \
        fonts-noto-cjk \
        libgomp1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY web/requirements.txt /app/requirements-web.txt
RUN pip install --no-cache-dir -r /app/requirements-web.txt

COPY src /app/src
COPY web /app/web
COPY chemical_database /app/chemical_database
COPY pictograms /app/pictograms
COPY hpstatements /app/hpstatements
COPY fonts /app/fonts
COPY config /app/config
COPY assets /app/assets
COPY ghs_templates /app/ghs_templates

RUN useradd --create-home --uid 1000 msds \
    && mkdir -p /data /app/web_data \
    && chown -R msds:msds /data /app

USER msds
ENV MSDS_DATA_DIR=/data \
    MSDS_HOST=0.0.0.0 \
    MSDS_PORT=18443
VOLUME ["/data"]
EXPOSE 18443

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${MSDS_PORT:-18443}/healthz" || exit 1

CMD ["python", "-m", "web.app"]
