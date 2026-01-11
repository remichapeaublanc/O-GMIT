# O-GMIT Prep Worker - Dockerfile
# Worker dédié à la génération des proxies FFmpeg (Brique 2)
# Isolé de l'API pour ne pas impacter sa réactivité
# Support Intel QSV via VAAPI (Orico CF56 Pro - Intel Iris Xe)

FROM python:3.11-slim

# Installer FFmpeg + drivers Intel VAAPI pour accélération matérielle QSV
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    intel-media-va-driver \
    libva-drm2 \
    vainfo \
    && rm -rf /var/lib/apt/lists/*

# Variable d'environnement pour VAAPI (driver iHD pour Intel Gen8+)
ENV LIBVA_DRIVER_NAME=iHD

WORKDIR /app

# Copier les requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code source
COPY src/ .

# Variables d'environnement par défaut
ENV PYTHONUNBUFFERED=1
ENV LOG_LEVEL=INFO

# Le worker tourne en boucle (pas de port exposé)
CMD ["python", "worker.py"]
