"""
O-GMIT Brique 1 - Notification Webhook vers Brique 2 (Prep)
============================================================
Notifie Brique 2 quand un job passe en VERIFIED_OK pour déclencher
le pipeline de préparation des rushes.

v1.0 - 2025-12-08

DESIGN:
- Notification best-effort (non bloquante, échoue silencieusement)
- Brique 2 garde le polling comme fallback si le webhook échoue
- Background task pour ne pas ralentir la vérification
"""

import os
import logging
import httpx
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Configuration depuis variables d'environnement
# Par défaut, utilise le nom du container Docker dans le même réseau
PREP_WEBHOOK_URL = os.environ.get(
    "PREP_WEBHOOK_URL",
    "http://ogmit-prep:9002/api/webhook/backup-complete"
)
PREP_WEBHOOK_TIMEOUT = int(os.environ.get("PREP_WEBHOOK_TIMEOUT", "5"))


async def notify_prep_brique(
    job_id: str,
    final_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    total_files: Optional[int] = None,
) -> bool:
    """
    Notifie Brique 2 qu'un job est VERIFIED_OK.

    Cette fonction est appelée en background task pour ne pas bloquer
    le thread principal de l'API.

    Args:
        job_id: ID du job Brique 1
        final_path: Chemin final des fichiers sur le NAS (/nas/...)
        operator_name: Nom du cadreur
        camera_name: Nom de la caméra
        shoot_date: Date de tournage (format YYYY-MM-DD)
        total_files: Nombre total de fichiers

    Returns:
        True si la notification a réussi, False sinon
    """
    payload = {
        "job_id": job_id,
        "final_path": final_path,
        "operator_name": operator_name,
        "camera_name": camera_name,
        "shoot_date": shoot_date,
        "total_files": total_files,
    }

    try:
        async with httpx.AsyncClient(timeout=PREP_WEBHOOK_TIMEOUT) as client:
            response = await client.post(
                PREP_WEBHOOK_URL,
                json=payload,
                headers={"Content-Type": "application/json"}
            )

            if response.status_code == 200:
                logger.info(f"[Job {job_id}] Notification Brique 2 envoyée avec succès")
                return True
            else:
                logger.warning(
                    f"[Job {job_id}] Notification Brique 2 échouée: "
                    f"HTTP {response.status_code} - {response.text[:100]}"
                )
                return False

    except httpx.ConnectError:
        logger.warning(
            f"[Job {job_id}] Notification Brique 2 échouée: "
            f"connexion refusée ({PREP_WEBHOOK_URL})"
        )
        return False
    except httpx.TimeoutException:
        logger.warning(
            f"[Job {job_id}] Notification Brique 2 échouée: "
            f"timeout ({PREP_WEBHOOK_TIMEOUT}s)"
        )
        return False
    except Exception as e:
        logger.warning(
            f"[Job {job_id}] Notification Brique 2 échouée: {e}"
        )
        return False


def notify_prep_brique_sync(job: Dict[str, Any]) -> None:
    """
    Version synchrone pour appel depuis background_tasks.add_task().

    Cette fonction crée une boucle async temporaire pour exécuter
    la notification.

    Args:
        job: Dictionnaire du job complet
    """
    import asyncio

    job_id = job.get("id", job.get("job_id", "?"))

    try:
        # Créer une nouvelle boucle pour le thread background
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            loop.run_until_complete(
                notify_prep_brique(
                    job_id=job_id,
                    final_path=job.get("final_path") or job.get("destination_path"),
                    operator_name=job.get("operator_name") or job.get("cadreur"),
                    camera_name=job.get("camera_name") or job.get("camera"),
                    shoot_date=job.get("shoot_date"),
                    total_files=job.get("total_files"),
                )
            )
        finally:
            loop.close()

    except Exception as e:
        logger.warning(f"[Job {job_id}] Erreur notification Brique 2: {e}")


# =============================================================================
# HELPER POUR INTÉGRATION
# =============================================================================

def should_notify_prep(old_status: str, new_status: str) -> bool:
    """
    Détermine si une notification doit être envoyée.

    Envoie une notification uniquement quand:
    - Le nouveau statut est VERIFIED_OK
    - L'ancien statut n'était PAS déjà VERIFIED_OK

    Cela évite les notifications dupliquées en cas de re-vérification
    d'un job déjà VERIFIED_OK.
    """
    return new_status == "VERIFIED_OK" and old_status != "VERIFIED_OK"
