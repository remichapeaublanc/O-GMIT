# O-GMIT Prep API - Dockerfile
# Backend FastAPI pour la préparation des rushes (Brique 2)
# v2.3 - Image Alpine légère (scan/metadata délégués au worker-meta)

FROM python:3.11-alpine

# Installer uniquement curl pour healthcheck
# FFprobe est dans worker-meta qui gère scan + classification + métadonnées
RUN apk add --no-cache curl

WORKDIR /app

# Copier les requirements et installer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code source
COPY src/ .

# Port API
EXPOSE 9002

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9002/health || exit 1

# Lancer l'API FastAPI
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9002"]
