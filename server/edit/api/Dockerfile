# O-GMIT Brique 4 - Edit API
# Backend FastAPI pour génération XML FCP7/Premiere + JSX ExtendScript
# v1.0.0 - Infrastructure Phase 0
#
# Volumes attendus (docker-compose):
#   - /app/mnt_data: Données NAS (rushes, proxies, XML exports)
#   - /app/shared_data: BDD partagées B1/B2/B3 (lecture seule)
#   - /app/config: Configuration YAML partagée
#   - /app/data: Données locales B4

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

# Créer les répertoires pour les templates JSX
RUN mkdir -p /app/templates/jsx

# Port API uniquement
EXPOSE 9004

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9004/health || exit 1

# Démarrage uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9004", "--reload"]
