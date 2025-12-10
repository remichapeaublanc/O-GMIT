"""
O-GMIT Brique 2 - Pipeline de Traitement (Simplifié)
=====================================================
Orchestration du flux de préparation des rushes.

Workflow manuel v2 (3 étapes):
1. SYNC     - Import depuis Brique 1 (statut SYNCED)
2. SCAN     - Worker-meta fait scan + classification + metadata (bouton dashboard)
3. PROXY    - Worker-proxy génère les proxies (bouton dashboard)

Le scan et l'extraction metadata sont maintenant gérés par worker-meta.
Ce fichier ne contient plus que l'orchestration proxy et création de tâches.

v2.0 - 2025-12-10 - Suppression fonctions legacy (scan, hash, index, extract)
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

import database as db

logger = logging.getLogger(__name__)


# =============================================================================
# MISE EN FILE D'ATTENTE PROXY
# =============================================================================

def queue_for_proxy(task_id: str) -> int:
    """
    Ajoute tous les rushes d'une tâche à la file d'attente proxy.

    Returns:
        Nombre de rushes mis en queue
    """
    rushes = db.get_rushes_by_task(task_id, proxy_status="PENDING")
    count = 0

    for rush in rushes:
        # Ignorer si action manuelle SKIP
        if rush.get("manual_action") == "SKIP":
            continue

        db.update_rush_proxy_status(rush["id"], "QUEUED")
        count += 1

    logger.info(f"Tâche {task_id}: {count} rushes en queue proxy")
    return count


# =============================================================================
# WORKFLOW MANUEL - ÉTAPE PROXY
# =============================================================================

def run_proxy_step(task_id: str) -> Dict[str, Any]:
    """
    Exécute uniquement l'étape PROXY (mise en queue).
    Le worker-proxy externe traitera la queue.

    Returns:
        Rapport de l'étape proxy
    """
    report = {
        "task_id": task_id,
        "step": "proxy",
        "started_at": datetime.now().isoformat(),
        "success": False,
        "error": None,
    }

    try:
        logger.info(f"[PROXY] Tâche {task_id}: Mise en queue des proxies")
        db.update_task_status(task_id, "PROXYING")

        queued_count = queue_for_proxy(task_id)
        report["queued_count"] = queued_count

        # Mettre à jour les stats
        db.update_task_stats(task_id)

        report["success"] = True
        report["completed_at"] = datetime.now().isoformat()

        logger.info(f"[PROXY] Tâche {task_id}: {queued_count} rushes en queue")
        return report

    except Exception as e:
        logger.error(f"[PROXY] Tâche {task_id}: Erreur - {e}")
        report["error"] = str(e)
        db.update_task_status(task_id, "ERROR", error_message=str(e))
        return report


# =============================================================================
# VÉRIFICATION COMPLETION
# =============================================================================

def check_task_completion(task_id: str) -> bool:
    """
    Vérifie si une tâche est complète (tous les proxies générés).
    Appelé par le worker après chaque proxy.

    Returns:
        True si la tâche est maintenant complète
    """
    rushes = db.get_rushes_by_task(task_id)

    pending = sum(1 for r in rushes if r["proxy_status"] in ("PENDING", "QUEUED", "PROCESSING"))
    errors = sum(1 for r in rushes if r["proxy_status"] == "ERROR")

    if pending == 0:
        # Tous les proxies sont traités
        db.update_task_stats(task_id)

        if errors > 0:
            db.update_task_status(task_id, "COMPLETED_WITH_ERRORS", f"{errors} erreurs de proxy")
        else:
            db.update_task_status(task_id, "COMPLETED")

        logger.info(f"Tâche {task_id} terminée: {len(rushes)} rushes, {errors} erreurs")
        return True

    return False


# =============================================================================
# CRÉATION DE TÂCHE (points d'entrée)
# =============================================================================

def create_task_from_webhook(
    job_id: str,
    final_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
) -> Optional[str]:
    """
    Crée une tâche depuis un webhook Brique 1.
    Vérifie d'abord si une tâche existe déjà pour ce job_id.

    Returns:
        task_id si créé, None si déjà existant
    """
    # Vérifier si déjà traité
    existing = db.get_task_by_job_id(job_id)
    if existing:
        logger.debug(f"Tâche déjà existante pour job {job_id}")
        return None

    task_id = db.create_task(
        source_path=final_path,
        source_type="webhook",
        job_id=job_id,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        priority=db.Priority.FIFO.value,
    )

    logger.info(f"Tâche créée depuis webhook: {task_id} (job: {job_id})")
    return task_id


def create_manual_task(
    source_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    priority: int = 1,
) -> str:
    """
    Crée une tâche manuelle (sans Brique 1).

    Returns:
        task_id
    """
    task_id = db.create_task(
        source_path=source_path,
        source_type="manual",
        job_id=None,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        priority=priority,
    )

    logger.info(f"Tâche manuelle créée: {task_id} ({source_path})")
    return task_id
