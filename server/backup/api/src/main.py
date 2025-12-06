"""
O-GMIT Orchestrator API v12.0
Point d'entrée principal - Architecture modulaire avec routes séparées

v12.0: CORS centralisés dans settings.yaml
v11.1: Heartbeat PWA pour tracking sessions agents web
v10.17.9: Fix encodage Unicode NFC/NFD (faux CORRUPTED sur fichiers avec accents)
v10.17.8: Ajout logging fichier (RotatingFileHandler)
"""
import os
import logging
from logging.handlers import RotatingFileHandler
import threading
import yaml

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Import des routers
from routes.health import router as health_router
from routes.state import router as state_router
from routes.jobs import router as jobs_router
from routes.uploads import router as uploads_router
from routes.config import router as config_router
from routes.admin import router as admin_router
from routes.cards import router as cards_router
from routes.activity import router as activity_router
from routes.system import router as system_router
from routes.logs import router as logs_router
from routes.pwa import router as pwa_router
from routes.sse import router as sse_router
from routes.auth import router as auth_router

# Import du nettoyage upload (tâche de fond)
from upload import cleanup_old_uploads

# v10.17.1: Import du module d'indexation SQLite pour détection doublons
import files_index

# --- CONFIGURATION LOGGING ---
log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
LOG_FILE = os.path.join(DATA_DIR, "api.log")

# Format des logs
log_format = '%(asctime)s - [API] - %(name)s - %(levelname)s - %(message)s'
formatter = logging.Formatter(log_format)

# Configuration du logger racine
root_logger = logging.getLogger()
root_logger.setLevel(log_level)

# Handler Console (stdout pour Docker)
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
root_logger.addHandler(console_handler)

# Handler Fichier (RotatingFileHandler)
# 5 Mo max par fichier, garde 3 archives (api.log, api.log.1, api.log.2, api.log.3)
try:
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,  # 5 Mo
        backupCount=3,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)
except Exception as e:
    print(f"⚠️ Impossible de créer le fichier de log {LOG_FILE}: {e}")

logger = logging.getLogger(__name__)

# Chemin de montage NAS
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_MOUNT", "/app/mnt_data")

# --- CHARGEMENT CONFIGURATION CENTRALISÉE ---
CONFIG_FILE = os.environ.get("CONFIG_FILE_PATH", "/app/config/settings.yaml")

def load_cors_origins():
    """
    Charge les origines CORS depuis settings.yaml.
    Génère automatiquement les origines à partir de network.* et urls.*
    """
    origins = []

    try:
        with open(CONFIG_FILE, 'r') as f:
            config = yaml.safe_load(f)

        # 1. URLs publiques (HTTPS)
        urls = config.get('urls', {})
        if urls.get('api'):
            origins.append(urls['api'])
        if urls.get('pwa'):
            origins.append(urls['pwa'])
        if urls.get('dashboard'):
            origins.append(urls['dashboard'])

        # 2. URLs locales générées depuis network.*
        network = config.get('network', {})
        nas_ip = network.get('nas_local_ip', 'localhost')
        nas_name = network.get('nas_local_name', 'localhost')
        nas_vpn = network.get('nas_vpn_name', 'localhost')
        api_port = network.get('api_port', 9001)

        # Ports des interfaces (PWA: 8010, Dashboard: 8501)
        local_ports = [8010, 8501, 8080]
        for port in local_ports:
            origins.append(f"http://{nas_ip}:{port}")
            origins.append(f"http://{nas_name}:{port}")
            origins.append(f"http://{nas_vpn}:{port}")

        # 3. Origines supplémentaires (localhost pour dev)
        cors_config = config.get('cors', {})
        extra = cors_config.get('extra_origins', [])
        origins.extend(extra)

        logger.info(f"CORS chargés depuis {CONFIG_FILE}: {len(origins)} origines")

    except Exception as e:
        logger.warning(f"Impossible de charger {CONFIG_FILE}: {e}")
        # Fallback minimal
        origins = [
            "http://localhost:8080",
            "http://localhost:8501",
            "http://localhost:5173",
        ]

    return origins

# --- APPLICATION FASTAPI ---
app = FastAPI(
    title="O-GMIT Orchestrator API",
    version="12.0.0",
    description="API de gestion des transferts de rushes vidéo"
)

# Configuration CORS (chargée depuis settings.yaml)
ALLOWED_ORIGINS = load_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-API-Token",
        "X-File-Path",
        "X-File-Path-B64",
        "X-Chunk-Index",
        "X-Total-Chunks",
        "X-Chunk-Hash",
        "X-PWA-Session",
        "X-Dashboard-Session",
        "Authorization"
    ],
    expose_headers=[
        "X-Upload-Id",
        "X-Chunk-Index",
        "X-File-Progress",
        "Content-Length",
        "Content-Range"
    ],
)


# --- INCLUSION DES ROUTERS ---
app.include_router(health_router)
app.include_router(state_router)
app.include_router(jobs_router)
app.include_router(uploads_router)
app.include_router(config_router)
app.include_router(admin_router)
app.include_router(cards_router)
app.include_router(activity_router)
app.include_router(system_router)
app.include_router(logs_router)
app.include_router(pwa_router)
app.include_router(sse_router)
app.include_router(auth_router)


# --- TÂCHES DE FOND ---
def _upload_cleanup_loop():
    """Nettoyage périodique des uploads PWA expirés."""
    import time
    while True:
        try:
            cleanup_old_uploads(timeout_hours=24)
        except Exception as e:
            logger.error(f"Erreur nettoyage uploads: {e}")
        time.sleep(3600)  # Toutes les heures


# Démarrer le thread de nettoyage
upload_cleanup_thread = threading.Thread(target=_upload_cleanup_loop, daemon=True)
upload_cleanup_thread.start()

# v10.17.1: Initialisation explicite de l'index SQLite (s'assurer qu'il est chargé)
try:
    stats = files_index.get_index_stats()
    logger.info(f"📊 Index SQLite: {stats.get('memory_entries', 0)} fichiers en mémoire")
except Exception as e:
    logger.warning(f"⚠️ Initialisation index SQLite: {e}")

logger.info(f"🚀 O-GMIT API v10.18 démarrée")
logger.info(f"📝 Logs fichier: {LOG_FILE}")

# v10.18: Log centralisé au démarrage
try:
    from unified_logs import log_system
    log_system("INFO", "API Server démarré (v10.18)", details={"log_file": LOG_FILE})
except Exception as e:
    logger.warning(f"⚠️ Unified logs non disponible: {e}")
