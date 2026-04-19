FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
  && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY app ./app
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

# Web UI (default 8080) + syslog UDP/TCP (default 514).
# Override via env; EXPOSE is informational only.
EXPOSE 8080
EXPOSE 514/udp
EXPOSE 514/tcp

ENTRYPOINT ["./entrypoint.sh"]
