# O-GMIT Prep Worker Metadata - Dockerfile
# Worker dédié à l'extraction des métadonnées FFprobe (Brique 2)
# v4.2.0: Ajout libltc pour extraction timecode LTC audio

FROM python:3.11-slim

# Installer FFmpeg (inclut ffprobe) et libltc pour décodage LTC
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libltc-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copier les requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code source
COPY src/ .

# Variables d'environnement
ENV PYTHONUNBUFFERED=1
ENV LOG_LEVEL=INFO

# Le worker tourne en boucle (pas de port exposé)
CMD ["python", "worker_meta.py"]
