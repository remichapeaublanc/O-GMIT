"""
O-GMIT B2 Prep - API Unifiée
============================
Point d'entrée principal de l'API Prep.

Architecture:
- 3 bases de données: prep_tasks.db, prep_queues.db, prep_files.db
- Orchestrateur v3 pour gestion automatique du pipeline
- Endpoints sous /api/*
- Authentification par token (partagée avec B1)

Version: voir version.py
Date: 2025-12-28
"""

import os
import logging
import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Dict

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from config import get_prep_config
from db import get_db
from auth import verify_token, reload_tokens
from version import __version__

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# LIFESPAN (Startup/Shutdown)
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Gère le cycle de vie de l'application."""
    logger.info("=" * 60)
    logger.info("O-GMIT B2 Prep API - Démarrage")
    logger.info("=" * 60)

    # Charger la configuration
    config = get_prep_config()
    logger.info(f"Configuration:")
    logger.info(f"  - data_mount: {config.data_mount}")
    logger.info(f"  - proxy_root: {config.proxy_root}")
    logger.info(f"  - backup_api_url: {config.backup_api_url}")

    # Initialiser les bases de données via get_db() (singleton)
    try:
        db = get_db()
        logger.info(f"Bases de données initialisées dans {db.data_dir}")

        # v3.3.0: Cleanup des workers orphelins au démarrage
        # (workers avec current_task_id != NULL après restart API)
        cleanup_result = db.queues.cleanup_orphan_workers()
        if cleanup_result["proxy_workers_reset"] > 0 or cleanup_result["scan_workers_reset"] > 0:
            logger.warning(f"🔧 [STARTUP] Workers orphelins réinitialisés: {cleanup_result}")
        else:
            logger.info("✅ Aucun worker orphelin détecté")

        # v3.3.0: Cleanup des tâches orphelines (PROXYING→QUEUED, SCANNING→READY)
        tasks_cleanup = db.tasks.cleanup_orphan_tasks()
        if tasks_cleanup["proxying_to_queued"] > 0 or tasks_cleanup["scanning_to_ready"] > 0:
            logger.warning(f"🔧 [STARTUP] Tâches orphelines réinitialisées: {tasks_cleanup}")

    except Exception as e:
        logger.error(f"Erreur initialisation bases de données: {e}")
        raise

    # Démarrer l'orchestrateur
    from orchestrator_v3 import get_orchestrator
    orchestrator = get_orchestrator()
    await orchestrator.start()
    logger.info("Orchestrateur démarré")

    # v3.2.0: Démarrer l'OutboxRelay pour envoi fiable des événements inter-briques
    outbox_relay = None
    try:
        import sys
        shared_path = "/app/mnt_shared"
        if shared_path not in sys.path:
            sys.path.insert(0, shared_path)
        from messaging import start_outbox_relay
        outbox_relay = start_outbox_relay()
        logger.info("📡 OutboxRelay démarré pour communication inter-briques")
    except ImportError as e:
        logger.debug(f"Module messaging non disponible: {e}")
    except Exception as e:
        logger.warning(f"⚠️ OutboxRelay non démarré: {e}")

    logger.info("=" * 60)
    logger.info("API prête - http://0.0.0.0:9002")
    logger.info("=" * 60)

    yield

    # Shutdown
    logger.info("Arrêt de l'API...")

    # v3.2.0: Arrêter l'OutboxRelay proprement
    if outbox_relay:
        try:
            from messaging import stop_outbox_relay
            stop_outbox_relay()
            logger.info("OutboxRelay arrêté")
        except Exception as e:
            logger.warning(f"Erreur arrêt OutboxRelay: {e}")

    await orchestrator.stop()
    logger.info("Orchestrateur arrêté")


# =============================================================================
# APPLICATION FASTAPI
# =============================================================================

app = FastAPI(
    title="O-GMIT B2 Prep API",
    description="API de préparation des rushes (génération proxies)",
    version=__version__,
    lifespan=lifespan,
)

# CORS - Origines autorisées (dashboard B2, workers internes)
# En développement: accepter localhost et IP NAS
CORS_ORIGINS = [
    "http://localhost:8502",       # Dashboard B2 local
    "http://127.0.0.1:8502",       # Dashboard B2 local
    "http://192.168.1.200:8502",   # Dashboard B2 NAS
    "http://ogmit-prep-dash",      # Dashboard B2 Docker interne
    "http://ogmit-prep-dash:80",   # Dashboard B2 Docker interne
    "http://localhost:9002",       # API elle-même (dev)
    "http://192.168.1.200:9002",   # API NAS
]

# En dev, ajouter wildcard si variable d'environnement
if os.environ.get("CORS_ALLOW_ALL", "").lower() == "true":
    CORS_ORIGINS = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token", "Authorization"],
)


# =============================================================================
# ROUTES
# =============================================================================

# Importer et monter le routeur principal
from api_v3 import router as api_router
app.include_router(api_router)


# Health check à la racine (PUBLIC - pas d'auth)
@app.get("/health")
async def root_health():
    """Health check à la racine."""
    from datetime import datetime
    return {
        "status": "ok",
        "version": __version__,
        "timestamp": datetime.utcnow().isoformat(),
        "auth_enabled": True
    }


# =============================================================================
# AUTHENTIFICATION
# =============================================================================

@app.get("/api/auth/validate")
async def validate_token_endpoint(token_info: Dict = Depends(verify_token)):
    """
    Valide un token API et retourne les informations utilisateur.
    Utilisé par le dashboard pour vérifier l'authentification.

    Header requis: X-API-Token
    """
    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "permissions": token_info.get("permissions", {}),
    }


@app.post("/api/auth/reload")
async def reload_tokens_endpoint(token_info: Dict = Depends(verify_token)):
    """
    Recharge les tokens depuis le fichier (admin uniquement).
    """
    if token_info.get("role") != "admin":
        raise HTTPException(403, "Permission refusée: admin requis")

    reload_tokens()
    return {"status": "reloaded", "message": "Tokens rechargés"}


# =============================================================================
# SYNC (protégé par authentification)
# =============================================================================

@app.post("/sync")
async def root_sync(token_info: Dict = Depends(verify_token)):
    """Synchronisation depuis B1 (alias de /api/sync/now). Nécessite authentification."""
    from brique1_sync_v3 import sync_all_verified_jobs, check_backup_api_health

    # Vérifier si B1 est accessible
    health = await check_backup_api_health()
    if not health.get("available"):
        raise HTTPException(503, f"B1 API not available: {health.get('error')}")

    # Lancer la synchronisation
    report = await sync_all_verified_jobs()

    return report


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=9002,
        reload=False,
        log_level="info"
    )
