# O-GMIT Brique 4 - Edit API
# Backend FastAPI pour génération XML FCP7/Premiere
# v12.2.0 - Architecture séparée (API seule, Dashboard dans container dédié)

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

# Port API uniquement
EXPOSE 9004

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9004/health || exit 1

# Démarrage uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9004", "--reload"]
