# O-GMIT Brique 3 - Operators Notes
# PWA Offline-First pour notes terrain et uploads invités

FROM python:3.11-slim

WORKDIR /app

# Dépendances système
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    nginx \
    && rm -rf /var/lib/apt/lists/*

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code source API
COPY src/ .

# PWA statique
COPY pwa/ /var/www/html/

# Configuration Nginx
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Ports: API 9002, PWA 8503
EXPOSE 9002 8503

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9002/health || exit 1

# Script de démarrage
COPY start.sh .
RUN chmod +x start.sh

CMD ["./start.sh"]
