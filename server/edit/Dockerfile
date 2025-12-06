# O-GMIT Brique 4 - Editor Assistant
# Génération XML FCP7 pour Premiere Pro

FROM python:3.11-slim

WORKDIR /app

# Dépendances système
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code source
COPY src/ .

# Ports: API 9003, Dashboard 8504
EXPOSE 9003 8504

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9003/health || exit 1

# Script de démarrage
COPY start.sh .
RUN chmod +x start.sh

CMD ["./start.sh"]
