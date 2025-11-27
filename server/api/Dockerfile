FROM python:3.11-slim

# --- CORRECTIF CRITIQUE : Logs instantanés ---
# Empêche Python de garder les logs en mémoire (Buffering).
# Indispensable pour voir les erreurs de démarrage dans Docker.
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ./src /app

# Uvicorn lance notre 'main.py' (FastAPI)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9000"]