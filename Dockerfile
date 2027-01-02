FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd -r synai && useradd -r -g synai -m -d /home/synai synai

WORKDIR /app
COPY pyproject.toml setup.py README.md LICENSE ./
COPY synai ./synai

RUN pip install --no-cache-dir . && chown -R synai:synai /app

USER synai
ENTRYPOINT ["synai-mcp"]
