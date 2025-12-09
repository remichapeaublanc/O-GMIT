# O-GMIT Brique 3 - Notes API
# Backend FastAPI pour notes terrain et uploads invités
# v12.2.0 - Architecture séparée (API seule, PWA dans container dédié)

FROM python:3.11-slim

WORKDIR /app

# Dépendances système
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Code source API
COPY src/ .

# Port API uniquement
EXPOSE 9003

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:9003/health || exit 1

# Démarrage uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9003", "--reload"]
