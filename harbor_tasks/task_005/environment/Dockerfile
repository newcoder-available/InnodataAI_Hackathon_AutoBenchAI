FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && \
    apt-get install -y --no-install-recommends git less && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone --no-tags https://github.com/pallets/click.git /app && \
    git config core.autocrlf false && \
    git checkout --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 && \
    python -m pip install --no-cache-dir pytest && \
    python -m pip install --no-cache-dir -e .
