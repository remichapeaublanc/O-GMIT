"""
Routes Activity Log - O-GMIT API v10.17
Historique centralisé de toutes les actions
"""
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from auth import verify_token, check_permission
from activity_log import (
    get_activity_log,
    get_activity_stats,
    purge_old_entries as purge_activity_log,
    format_entry_for_display
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/activity-log", tags=["Activity Log"])


@router.get("")
def api_get_activity_log(
    limit: int = 100,
    offset: int = 0,
    action: Optional[str] = None,
    source: Optional[str] = None,
    days: Optional[int] = None,
    token_info: Dict = Depends(verify_token)
):
    """
    Récupère le log d'activité avec filtres optionnels.

    Requires: Permission can_view_debug

    Query params:
        limit: Nombre max d'entrées (défaut: 100)
        offset: Pagination (défaut: 0)
        action: Filtrer par type d'action
        source: Filtrer par source (dashboard, pwa, agent_macos, api)
        days: Limiter aux N derniers jours
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    result = get_activity_log(
        limit=limit,
        offset=offset,
        action_filter=action,
        source_filter=source,
        since_days=days
    )

    return result


@router.get("/stats")
def api_get_activity_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques du log d'activité.

    Requires: Permission can_view_debug
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    return get_activity_stats()


@router.post("/purge")
def api_purge_activity_log(
    days: int = 30,
    token_info: Dict = Depends(verify_token)
):
    """
    Purge les anciennes entrées du log d'activité.

    Requires: Permission can_reload_config

    Args:
        days: Nombre de jours de rétention (défaut: 30)
    """
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_reload_config"
        )

    removed = purge_activity_log(days=days)
    return {"status": "success", "removed_count": removed}


@router.get("/formatted")
def api_get_formatted_activity_log(
    limit: int = 50,
    days: Optional[int] = 7,
    token_info: Dict = Depends(verify_token)
):
    """
    Récupère le log d'activité formaté pour affichage humain.

    Requires: Permission can_view_debug
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    result = get_activity_log(limit=limit, since_days=days)
    formatted = [format_entry_for_display(e) for e in result.get("entries", [])]

    return {
        "entries": formatted,
        "total": result.get("total", 0),
        "filtered": result.get("filtered", 0)
    }
