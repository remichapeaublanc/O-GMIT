# O-GMIT Prep API - Dockerfile
# Backend FastAPI pour la préparation des rushes (Brique 2)
# v2.4 - Support détection Intel QSV (Orico CF56 Pro)

FROM python:3.11-alpine

# Installer curl (healthcheck) + FFmpeg + drivers Intel VAAPI (détection QSV)
RUN apk add --no-cache \
    curl \
    ffmpeg \
    intel-media-driver \
    libva-intel-driver

# Variable d'environnement pour VAAPI (driver iHD pour Intel Gen8+)
ENV LIBVA_DRIVER_NAME=iHD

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
# v2.5: 4 workers pour gérer les requêtes en parallèle (dashboard + workers)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9002", "--workers", "4"]
