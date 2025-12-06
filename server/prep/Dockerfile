# O-GMIT Brique 2 - Rushes Preparation
# Filtrage multi-fabricants, organisation, génération proxies

FROM python:3.11-slim

WORKDIR /app

# Dépendances système + FFmpeg avec QSV (Intel Quick Sync)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ffmpeg \
    mediainfo \
    && rm -rf /var/lib/apt/lists/*

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code source
COPY src/ .

# Ports: API 9001, Dashboard 8502
EXPOSE 9001 8502

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9001/health || exit 1

# Script de démarrage
COPY start.sh .
RUN chmod +x start.sh

CMD ["./start.sh"]
