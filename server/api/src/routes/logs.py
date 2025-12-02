"""
Routes API pour les logs centralisés
O-GMIT v10.18
"""

from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Optional, Dict
import logging

from auth import verify_token, check_permission
from unified_logs import (
    get_logs, get_logs_stats, purge_old_logs, clear_all_logs,
    log, info, warning, error
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/api/logs")
def api_get_logs(
    limit: int = Query(100, ge=1, le=1000, description="Nombre d'entrées à retourner"),
    offset: int = Query(0, ge=0, description="Pagination"),
    level: Optional[str] = Query(None, description="Niveau minimum (DEBUG, INFO, WARNING, ERROR)"),
    source: Optional[str] = Query(None, description="Source (api, dashboard, agent_macos, pwa, system)"),
    category: Optional[str] = Query(None, description="Catégorie (auth, job, upload, config, agent, system)"),
    search: Optional[str] = Query(None, description="Recherche texte dans message"),
    job_id: Optional[str] = Query(None, description="Filtrer par job ID"),
    client_id: Optional[str] = Query(None, description="Filtrer par client ID"),
    since_hours: Optional[int] = Query(None, ge=1, description="Logs des N dernières heures"),
    since_days: Optional[int] = Query(None, ge=1, description="Logs des N derniers jours"),
    token_info: Dict = Depends(verify_token)
):
    """
    Récupère les logs centralisés avec filtres.

    Niveaux disponibles (hiérarchiques):
    - DEBUG: Tous les logs
    - INFO: INFO + WARNING + ERROR
    - WARNING: WARNING + ERROR
    - ERROR: Seulement ERROR

    Sources disponibles:
    - api: Serveur API
    - dashboard: Dashboard Streamlit
    - agent_macos: Agents macOS natifs
    - pwa: Agents Web PWA
    - system: Événements système

    Catégories disponibles:
    - auth: Authentification
    - job: Tâches de transfert
    - upload: Uploads (chunks, fichiers)
    - config: Configuration
    - agent: Connexions/déconnexions agents
    - system: Système (démarrage, arrêt)
    """
    # Vérifier permission (au minimum can_view_debug pour voir les logs)
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(status_code=403, detail="Permission can_view_debug requise")

    # Validation niveau
    if level and level not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise HTTPException(status_code=400, detail="Niveau invalide. Valeurs: DEBUG, INFO, WARNING, ERROR")

    # Validation source
    if source and source not in ("api", "dashboard", "agent_macos", "pwa", "system"):
        raise HTTPException(status_code=400, detail="Source invalide. Valeurs: api, dashboard, agent_macos, pwa, system")

    result = get_logs(
        limit=limit,
        offset=offset,
        level=level,
        source=source,
        category=category,
        search=search,
        job_id=job_id,
        client_id=client_id,
        since_hours=since_hours,
        since_days=since_days
    )

    return result


@router.get("/api/logs/stats")
def api_get_logs_stats(token_info: Dict = Depends(verify_token)):
    """Retourne des statistiques sur les logs."""
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(status_code=403, detail="Permission can_view_debug requise")

    return get_logs_stats()


@router.post("/api/logs")
def api_post_log(
    level: str = Query(..., description="Niveau (DEBUG, INFO, WARNING, ERROR)"),
    source: str = Query(..., description="Source (api, dashboard, agent_macos, pwa, system)"),
    message: str = Query(..., min_length=1, max_length=2000, description="Message du log"),
    actor: Optional[str] = Query(None, description="Auteur de l'action"),
    category: Optional[str] = Query(None, description="Catégorie métier"),
    job_id: Optional[str] = Query(None, description="Job ID concerné"),
    client_id: Optional[str] = Query(None, description="Client ID concerné"),
    token_info: Dict = Depends(verify_token)
):
    """
    Permet aux clients (agents) d'envoyer des logs au serveur central.
    Utile pour les agents macOS et PWA qui veulent centraliser leurs logs.
    """
    # Extraire le client_id du token si non fourni
    if not client_id:
        client_id = token_info.get("name")

    # Déterminer la source automatiquement si elle correspond au type de token
    # (Les agents PWA utilisent généralement des tokens "team" ou "guest")

    success = log(
        level=level,
        source=source,
        message=message,
        actor=actor or token_info.get("name"),
        category=category,
        job_id=job_id,
        client_id=client_id
    )

    if success:
        return {"status": "ok", "message": "Log enregistré"}
    else:
        raise HTTPException(status_code=500, detail="Erreur enregistrement log")


@router.delete("/api/logs/purge")
def api_purge_logs(
    days: int = Query(7, ge=1, le=365, description="Garder les logs des N derniers jours"),
    token_info: Dict = Depends(verify_token)
):
    """Purge les logs plus anciens que N jours (action admin)."""
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(status_code=403, detail="Permission admin requise")

    removed = purge_old_logs(days=days)

    # Logger cette action
    info("api", f"Purge des logs: {removed} entrées supprimées (> {days} jours)",
         actor=token_info.get("name"), category="config")

    return {"status": "ok", "removed": removed, "retention_days": days}


@router.delete("/api/logs/clear")
def api_clear_logs(token_info: Dict = Depends(verify_token)):
    """Vide tous les logs (action admin dangereuse)."""
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(status_code=403, detail="Permission admin requise")

    if clear_all_logs():
        # Logger cette action (sera la première entrée du nouveau fichier)
        warning("api", "Tous les logs ont été effacés",
                actor=token_info.get("name"), category="config")
        return {"status": "ok", "message": "Tous les logs ont été effacés"}
    else:
        raise HTTPException(status_code=500, detail="Erreur lors de la suppression des logs")
