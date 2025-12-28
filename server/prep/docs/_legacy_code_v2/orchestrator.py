"""
O-GMIT Brique 2 - Pipeline Orchestrator
========================================
Thread async qui gère le pipeline automatique selon le mode configuré.

Responsabilités:
- Poll B1 si mode FULL_AUTO (récupération automatique des nouveaux jobs)
- Passe les tâches SYNCED → SCANNING si mode AUTO/SEMI
- Passe les tâches SCANNED → QUEUED si rushes détectés
- Passe les tâches SCANNED sans rushes → COMPLETED

Architecture:
- Tourne en background dans l'API (thread asyncio)
- Poll la base toutes les 5 secondes
- Respecte le mode configuré dans pipeline_config

v1.0 - 2025-12-12
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

import database as db
from pipeline import run_proxy_step

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    """
    Orchestrateur du pipeline B2 Prep.

    Gère automatiquement les transitions entre étapes selon le mode:
    - MANUAL: Ne fait rien (tout est déclenché par l'utilisateur)
    - SEMI_AUTO: Enchaîne Scan→Proxy après déclenchement utilisateur
    - FULL_AUTO: Poll B1 + traitement automatique de toutes les tâches
    """

    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._poll_interval = 5  # secondes
        self._last_sync_time: Optional[datetime] = None

    async def start(self):
        """Démarre l'orchestrateur en background."""
        if self._running:
            logger.warning("Orchestrateur déjà en cours d'exécution")
            return

        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("Pipeline Orchestrator démarré")

    async def stop(self):
        """Arrête proprement l'orchestrateur."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Pipeline Orchestrator arrêté")

    async def _poll_loop(self):
        """
        Boucle principale de l'orchestrateur.

        Toutes les 5 secondes:
        1. Vérifie le mode en base
        2. Si FULL_AUTO: vérifie si sync B1 nécessaire
        3. Si AUTO/SEMI: traite les tâches en attente
        """
        logger.info("Boucle d'orchestration démarrée")

        while self._running:
            try:
                # Récupérer la config
                config = db.get_pipeline_config()
                mode = config.get("mode", "MANUAL")

                if mode == "MANUAL":
                    # Mode manuel: on ne fait rien
                    pass

                elif mode == "FULL_AUTO":
                    # Mode full auto: sync B1 + traitement automatique
                    await self._handle_full_auto(config)

                elif mode == "SEMI_AUTO":
                    # Mode semi-auto: juste enchaîner après scan
                    await self._handle_semi_auto()

            except Exception as e:
                logger.error(f"Erreur dans la boucle d'orchestration: {e}")

            # Attendre avant le prochain poll
            await asyncio.sleep(self._poll_interval)

    async def _handle_full_auto(self, config: dict):
        """
        Gère le mode FULL_AUTO.

        1. Poll B1 selon l'intervalle configuré
        2. Passe les tâches SYNCED → SCANNING (respect max_concurrent)
        3. Passe les tâches SCANNED → QUEUED ou COMPLETED
        """
        # 1. Sync B1 si nécessaire
        auto_sync_enabled = config.get("auto_sync_enabled", False)
        auto_sync_interval = config.get("auto_sync_interval", 60)

        if auto_sync_enabled:
            now = datetime.now()
            should_sync = False

            if self._last_sync_time is None:
                should_sync = True
            else:
                elapsed = (now - self._last_sync_time).total_seconds()
                should_sync = elapsed >= auto_sync_interval

            if should_sync:
                await self._sync_from_b1()
                self._last_sync_time = now

        # 2. Traiter les tâches SYNCED → SCANNING
        await self._process_synced_to_scanning(config)

        # 3. Traiter les tâches SCANNED → QUEUED ou COMPLETED
        await self._process_scanned_tasks()

    async def _handle_semi_auto(self):
        """
        Gère le mode SEMI_AUTO.

        En semi-auto, l'utilisateur déclenche le traitement via le bouton "Traiter".
        L'orchestrateur ne fait qu'enchaîner automatiquement après le scan.

        Donc on traite seulement les tâches SCANNED.
        """
        await self._process_scanned_tasks()

    async def _sync_from_b1(self):
        """
        Synchronise depuis B1 (mode FULL_AUTO).

        Essaie d'abord l'API B1, puis fallback sur tasks.json si nécessaire.
        """
        try:
            from brique1_sync import sync_all_verified_jobs, check_backup_api_health

            # Vérifier si B1 est accessible
            health = await check_backup_api_health()

            if health.get("available"):
                # Sync via API
                report = await sync_all_verified_jobs()
                if report.get("tasks_created", 0) > 0:
                    logger.info(f"Auto-sync B1: {report['tasks_created']} nouvelles tâches")
                db.update_last_auto_sync()
            else:
                # Fallback: tasks.json
                logger.warning(f"API B1 non disponible: {health.get('error')}, tentative fallback tasks.json")
                await self._sync_from_tasks_json()

        except Exception as e:
            logger.error(f"Erreur sync B1: {e}")

    async def _sync_from_tasks_json(self):
        """
        Fallback: sync depuis le fichier tasks.json partagé.

        Ce fichier est écrit par B1 et lu par B2 en fallback.
        """
        import os
        import json

        tasks_json_path = "/app/mnt_data/shared/data/tasks.json"

        if not os.path.exists(tasks_json_path):
            logger.warning(f"tasks.json non trouvé: {tasks_json_path}")
            return

        try:
            with open(tasks_json_path, "r") as f:
                tasks_data = json.load(f)

            # Traiter les jobs VERIFIED_OK
            jobs = tasks_data.get("jobs", [])
            created = 0

            for job in jobs:
                if job.get("status") == "VERIFIED_OK":
                    job_id = job.get("job_id") or job.get("id")

                    # Vérifier si tâche existe déjà
                    existing = db.get_task_by_job_id(job_id)
                    if existing:
                        continue

                    # Créer la tâche
                    from pipeline import create_task_from_webhook
                    task_id = create_task_from_webhook(
                        job_id=job_id,
                        final_path=job.get("final_path", ""),
                        operator_name=job.get("operator_name"),
                        camera_name=job.get("camera_name"),
                        shoot_date=job.get("shoot_date"),
                    )
                    if task_id:
                        created += 1

            if created > 0:
                logger.info(f"Sync tasks.json: {created} nouvelles tâches créées")
                db.update_last_auto_sync()

        except Exception as e:
            logger.error(f"Erreur lecture tasks.json: {e}")

    async def _process_synced_to_scanning(self, config: dict):
        """
        Passe les tâches SYNCED → SCANNING (mode FULL_AUTO).

        Respecte la limite de scans concurrents.
        """
        max_concurrent = config.get("max_concurrent_scans", 3)
        running_scans = db.get_running_scans_count()

        if running_scans >= max_concurrent:
            # Limite atteinte, on attend
            return

        # Nombre de slots disponibles
        available_slots = max_concurrent - running_scans

        # Récupérer les tâches prêtes
        tasks_ready = db.get_tasks_ready_for_scan(limit=available_slots)

        for task in tasks_ready:
            task_id = task["id"]
            db.update_task_status(task_id, "SCANNING")
            logger.info(f"[FULL_AUTO] Tâche {task_id} → SCANNING")

    async def _process_scanned_tasks(self):
        """
        Traite les tâches après scan:
        - Si rushes > 0 → met en queue pour proxy (QUEUED)
        - Si rushes = 0 → COMPLETED directement
        """
        # 1. Tâches sans rushes → COMPLETED
        tasks_no_rushes = db.get_tasks_scanned_no_rushes()
        for task in tasks_no_rushes:
            task_id = task["id"]
            db.update_task_status(task_id, "COMPLETED")
            logger.info(f"Tâche {task_id} → COMPLETED (aucun rush master)")

        # 2. Tâches avec rushes → lancer proxy
        tasks_with_rushes = db.get_tasks_ready_for_proxy()
        for task in tasks_with_rushes:
            task_id = task["id"]
            rush_count = task.get("rush_count", 0)

            try:
                report = run_proxy_step(task_id)
                if report.get("success"):
                    logger.info(f"Tâche {task_id} → PROXYING ({rush_count} rushes en queue)")
                else:
                    logger.error(f"Erreur lancement proxy pour {task_id}: {report.get('error')}")
            except Exception as e:
                logger.error(f"Exception lancement proxy pour {task_id}: {e}")


# Instance globale de l'orchestrateur
_orchestrator: Optional[PipelineOrchestrator] = None


def get_orchestrator() -> PipelineOrchestrator:
    """Récupère l'instance globale de l'orchestrateur."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = PipelineOrchestrator()
    return _orchestrator


async def start_orchestrator():
    """Démarre l'orchestrateur (appelé au startup de l'API)."""
    orchestrator = get_orchestrator()
    await orchestrator.start()


async def stop_orchestrator():
    """Arrête l'orchestrateur (appelé au shutdown de l'API)."""
    orchestrator = get_orchestrator()
    await orchestrator.stop()
