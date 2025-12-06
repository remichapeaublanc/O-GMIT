"""
Routes State - O-GMIT API v11.1
Endpoint principal pour récupérer l'état complet du système

v11.1: Sessions PWA avec token_name et role
v11.0.10: Tracking des sessions dashboard (qui utilise l'interface)
v10.19: Ajout du scan périodique des transferts (transferred_files/size)
v10.18: Ajout _sync_agent_jobs_status() pour détecter déconnexion agent macOS
        (fonctionnalité qui manquait depuis le début - parité avec PWA)
        Timeouts configurables via constants.yaml
"""
import time
import logging
import uuid
from typing import Dict

from fastapi import APIRouter, Depends, Header

from auth import verify_token
from state import get_full_state, register_dashboard_session, get_active_dashboard_sessions, get_active_pwa_sessions
from upload import get_active_pwa_clients, _load_uploads_state
from progress_cache import get_heartbeat_info, enrich_jobs_with_cache
from constants import AGENT_MACOS_DISCONNECTION_TIMEOUT, AGENT_PWA_DISCONNECTION_TIMEOUT
from transfer_scanner import get_all_transfer_progress

logger = logging.getLogger(__name__)

router = APIRouter(tags=["State"])


@router.get("/api/state")
def get_state(
    token_info: Dict = Depends(verify_token),
    x_dashboard_session: str = Header(None, alias="X-Dashboard-Session")
):
    """
    Retourne l'état complet (jobs, drives, heartbeats, clients PWA, sessions dashboard).
    Requiert authentification.

    v11.0.10: Le header X-Dashboard-Session permet de tracker les sessions actives.
    """
    state = get_full_state()

    # v11.0.10: Enregistrer la session dashboard si header présent
    if x_dashboard_session:
        register_dashboard_session(
            session_id=x_dashboard_session,
            token_name=token_info.get("name", "Unknown"),
            role=token_info.get("role", "guest")
        )

    # Ajouter les clients PWA actifs (uploads en cours)
    state["pwa_clients"] = get_active_pwa_clients()

    # v11.0.10: Ajouter les sessions dashboard actives
    state["dashboard_sessions"] = get_active_dashboard_sessions()

    # v11.1: Ajouter les sessions PWA actives (agents web connectés)
    state["pwa_sessions"] = get_active_pwa_sessions()

    # v10.18: Synchroniser l'état des jobs Agent macOS (déconnexion)
    _sync_agent_jobs_status(state)

    # Synchroniser l'état des jobs PWA
    _sync_pwa_jobs_status(state)

    # Enrichir avec les données du cache mémoire
    state["jobs"] = enrich_jobs_with_cache(state.get("jobs", []))

    # v10.19: Enrichir les jobs RUNNING avec les données du scanner de transferts
    _enrich_with_transfer_scan(state)

    # Ajouter le heartbeat info pour le cache client
    heartbeat = get_heartbeat_info()
    state["_heartbeat"] = {
        "hash": heartbeat["state_hash"],
        "version": heartbeat["version"]
    }

    return state


def _enrich_with_transfer_scan(state: dict):
    """
    v10.19: Enrichit les jobs RUNNING avec transferred_files/size depuis le scanner.

    Pour les jobs Agent macOS en cours de transfert, le scanner de fond
    calcule périodiquement le nombre de fichiers et la taille dans le
    dossier de destination.
    """
    transfer_progress = get_all_transfer_progress()

    if not transfer_progress:
        return

    for job in state.get("jobs", []):
        job_id = job.get("id")

        # Ne pas enrichir les jobs PWA (ils ont leur propre comptage)
        if job.get("_pwa_upload"):
            continue

        # Seulement pour les jobs actifs
        if job.get("status") not in ("RUNNING", "RESUMING", "VERIFYING_SERVER"):
            continue

        progress_data = transfer_progress.get(job_id)
        if progress_data and progress_data.get("error") is None:
            # Mettre à jour seulement si on a des données valides
            job["transferred_files"] = progress_data.get("transferred_files", 0)
            job["transferred_size"] = progress_data.get("transferred_size", 0)


def _sync_agent_jobs_status(state: dict):
    """
    v10.18: Synchronise l'état des jobs Agent macOS en fonction des heartbeats.

    Cette fonction détecte les agents déconnectés et met à jour le statut
    des jobs RUNNING pour indiquer la déconnexion.

    Statuts:
    - RUNNING: Agent actif (heartbeat < 30s)
    - DISCONNECTED: Agent déconnecté (heartbeat > 30s)

    Note: Cette fonctionnalité manquait depuis le début.
    Elle apporte la parité avec la gestion des jobs PWA.
    """
    now = time.time()
    heartbeats = state.get("heartbeats", {})

    # Statuts actifs qui doivent passer en DISCONNECTED si l'agent est absent
    ACTIVE_STATUSES = {"RUNNING", "PAUSED", "PAUSING", "RESUMING"}

    for job in state.get("jobs", []):
        # Ignorer les jobs PWA (gérés par _sync_pwa_jobs_status)
        if job.get("_pwa_upload"):
            continue

        # Ignorer les jobs qui ne sont pas actifs
        if job.get("status") not in ACTIVE_STATUSES:
            continue

        # Ignorer les jobs archivés/masqués
        if job.get("archived", False) or not job.get("visible", True):
            continue

        # Vérifier si l'agent est encore actif
        agent_id = job.get("agent_id")
        if not agent_id:
            continue

        last_heartbeat = heartbeats.get(agent_id, 0)

        # Si heartbeat est 0, l'agent n'a jamais été vu ou a été nettoyé
        if last_heartbeat == 0:
            job["status"] = "DISCONNECTED"
            job["speed"] = "⚠️ Agent déconnecté"
            job["error_message"] = "Agent macOS déconnecté - relancez l'agent pour reprendre"
            continue

        age = now - last_heartbeat

        # v10.18: Timeout configurable via constants.yaml
        if age > AGENT_MACOS_DISCONNECTION_TIMEOUT:
            job["status"] = "DISCONNECTED"

            # Message d'erreur informatif avec temps lisible
            if age < 60:
                job["speed"] = f"⚠️ Déconnecté depuis {int(age)}s"
            elif age < 3600:
                minutes = int(age / 60)
                job["speed"] = f"⚠️ Déconnecté depuis {minutes}min"
            elif age < 86400:
                hours = int(age / 3600)
                job["speed"] = f"⚠️ Déconnecté depuis {hours}h"
            else:
                days = int(age / 86400)
                job["speed"] = f"⚠️ Déconnecté depuis {days}j"

            job["error_message"] = "Agent macOS déconnecté - relancez l'agent pour reprendre"

            # Note: On ne logue pas ici car cette fonction est appelée à chaque requête
            # et le statut DISCONNECTED n'est pas persisté (c'est voulu - si l'agent revient
            # le job redeviendra RUNNING automatiquement)


def _sync_pwa_jobs_status(state: dict):
    """
    Synchronise l'état des jobs PWA en fonction de uploads_state.json.

    Statuts PWA:
    - RUNNING: Upload actif (activité < 10s)
    - PAUSED: Upload en pause volontaire
    - DISCONNECTED: PWA déconnectée (> 10s sans activité)
    - TRANSFER_ERROR: Erreur de transfert signalée
    """
    now = time.time()

    # Charger l'état des uploads PWA
    try:
        uploads_state = _load_uploads_state()
    except Exception:
        return

    # Index des uploads
    uploads_by_id = {}
    for upload_id, upload_info in uploads_state.get("uploads", {}).items():
        uploads_by_id[upload_id] = upload_info
        job_id = upload_info.get("job_id")
        if job_id:
            uploads_by_id[job_id] = upload_info

    # Mise à jour des jobs PWA
    for job in state.get("jobs", []):
        if not job.get("_pwa_upload"):
            continue

        job_id = job.get("id", "")
        upload_id = job.get("upload_id", "")
        upload_info = uploads_by_id.get(job_id) or uploads_by_id.get(upload_id)

        if not upload_info:
            continue

        upload_status = upload_info.get("status", "")
        last_activity = upload_info.get("updated_at", 0)
        age = now - last_activity

        # v10.18: Détection déconnexion PWA - timeout configurable via constants.yaml
        if job.get("status") == "RUNNING" and age > AGENT_PWA_DISCONNECTION_TIMEOUT:
            job["status"] = "DISCONNECTED"
            # Message avec temps lisible
            if age < 60:
                job["speed"] = f"⚠️ Déconnecté depuis {int(age)}s"
            elif age < 3600:
                minutes = int(age / 60)
                job["speed"] = f"⚠️ Déconnecté depuis {minutes}min"
            elif age < 86400:
                hours = int(age / 3600)
                job["speed"] = f"⚠️ Déconnecté depuis {hours}h"
            else:
                days = int(age / 86400)
                job["speed"] = f"⚠️ Déconnecté depuis {days}j"
            job["error_message"] = "Agent web déconnecté - relancez l'agent pour reprendre"

        # Synchronisation des erreurs
        if upload_status == "error" and job.get("status") == "RUNNING":
            job["status"] = "TRANSFER_ERROR"
            job["speed"] = "Erreur"
