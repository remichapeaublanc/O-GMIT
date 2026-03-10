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
from routes.webhook import router as webhook_router  # v10.17.9: Réception events B2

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

# v12.6: Import version depuis constants.py (source de vérité unique)
try:
    from constants import API_VERSION
except ImportError:
    API_VERSION = "1.5.0"  # Fallback

# Handler Fichier (RotatingFileHandler)
# v12.6: Configuration chargée depuis constants.yaml
try:
    from constants import LOG_MAX_BYTES, LOG_BACKUP_COUNT
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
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
# v12.6: network.yaml pour les ports et IPs
NETWORK_FILE = os.path.join(os.path.dirname(CONFIG_FILE), "network.yaml")


def load_cors_origins():
    """
    v12.6: Charge les origines CORS depuis settings.yaml et network.yaml.
    Les ports sont maintenant chargés depuis network.yaml (source de vérité unique).
    """
    origins = []

    try:
        # Charger settings.yaml pour URLs publiques et extra_origins
        with open(CONFIG_FILE, 'r') as f:
            config = yaml.safe_load(f)

        # Charger network.yaml pour les IPs et ports (v12.6)
        network_config = {}
        if os.path.exists(NETWORK_FILE):
            with open(NETWORK_FILE, 'r') as f:
                network_config = yaml.safe_load(f) or {}

        # 1. URLs publiques (HTTPS) depuis settings.yaml
        urls = config.get('urls', {})
        if urls.get('api'):
            origins.append(urls['api'])
        if urls.get('pwa'):
            origins.append(urls['pwa'])
        if urls.get('dashboard'):
            origins.append(urls['dashboard'])

        # 2. URLs locales générées depuis network.yaml (v12.6)
        network = network_config.get('network', {})
        nas_ip = network.get('nas_ip', '192.168.1.100')
        nas_hostname = network.get('nas_hostname', '')

        # Ports des interfaces depuis network.yaml (v12.6: plus de hardcoding)
        ports = network_config.get('ports', {})
        interface_ports = []

        # Backup: dashboard et PWA
        backup_ports = ports.get('backup', {})
        if backup_ports.get('dash'):
            interface_ports.append(backup_ports['dash'])
        if backup_ports.get('pwa'):
            interface_ports.append(backup_ports['pwa'])

        # Prep: dashboard
        prep_ports = ports.get('prep', {})
        if prep_ports.get('dash'):
            interface_ports.append(prep_ports['dash'])

        # Hub
        if ports.get('hub'):
            interface_ports.append(ports['hub'])

        # VPN hostname (Tailscale)
        vpn = network_config.get('vpn', {})
        nas_vpn = vpn.get('nas_tailscale_hostname', '')

        # Génération des origines pour chaque port et chaque host
        for port in interface_ports:
            origins.append(f"http://{nas_ip}:{port}")
            if nas_hostname:
                origins.append(f"http://{nas_hostname}:{port}")
            if nas_vpn:
                origins.append(f"http://{nas_vpn}:{port}")

        # 3. Origines supplémentaires (localhost pour dev, etc.)
        cors_config = config.get('cors', {})
        extra = cors_config.get('extra_origins', [])
        origins.extend(extra)

        logger.info(f"CORS chargés depuis {CONFIG_FILE}: {len(origins)} origines")

    except Exception as e:
        logger.warning(f"Impossible de charger {CONFIG_FILE}: {e}")
        # Fallback minimal - ne devrait jamais arriver en production
        origins = [
            "http://localhost:8501",
            "http://localhost:8010",
        ]

    return origins

# --- APPLICATION FASTAPI ---
app = FastAPI(
    title="O-GMIT B1 Backup API",
    version=API_VERSION,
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
app.include_router(webhook_router)  # v10.17.9: Réception events B2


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

# v10.17.9: Démarrer l'OutboxRelay pour envoi fiable des événements inter-briques
try:
    import sys
    shared_path = "/app/mnt_shared"
    if shared_path not in sys.path:
        sys.path.insert(0, shared_path)
    from messaging import start_outbox_relay
    start_outbox_relay()
    logger.info("📡 OutboxRelay démarré pour communication inter-briques")
except ImportError as e:
    logger.debug(f"Module messaging non disponible: {e}")
except Exception as e:
    logger.warning(f"⚠️ OutboxRelay non démarré: {e}")

# v10.17.1: Initialisation explicite de l'index SQLite (s'assurer qu'il est chargé)
try:
    stats = files_index.get_index_stats()
    logger.info(f"📊 Index SQLite: {stats.get('memory_entries', 0)} fichiers en mémoire")
except Exception as e:
    logger.warning(f"⚠️ Initialisation index SQLite: {e}")

logger.info(f"🚀 O-GMIT B1 Backup API v{API_VERSION} démarrée")
logger.info(f"📝 Logs fichier: {LOG_FILE}")

# Log centralisé au démarrage
try:
    from unified_logs import log_system
    log_system("INFO", f"API Server démarré (v{API_VERSION})", details={"log_file": LOG_FILE})
except Exception as e:
    logger.warning(f"⚠️ Unified logs non disponible: {e}")
