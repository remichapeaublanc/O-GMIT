# O-GMIT Prep API - Dockerfile
# Backend FastAPI pour la préparation des rushes (Brique 2)

FROM python:3.11-slim

# Installer FFmpeg pour la génération des proxies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copier les requirements et installer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code source
COPY src/ .

# Port API
EXPOSE 9002

# Lancer l'API FastAPI
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9002", "--reload"]
