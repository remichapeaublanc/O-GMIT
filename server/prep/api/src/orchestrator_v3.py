"""
O-GMIT Brique 2 - Pipeline Orchestrator v3
==========================================
Thread async qui gère le pipeline automatique selon le mode configuré.

Version 3: Utilise la nouvelle architecture DatabaseManager.

Responsabilités:
- Poll B1 si mode SEMI_AUTO ou FULL_AUTO (avec auto_sync_enabled)
- Passe les tâches READY → SCANNING si mode FULL_AUTO
- Passe les tâches SCANNED → QUEUED si rushes détectés
- Passe les tâches SCANNED sans rushes → DONE directement

Architecture:
- Tourne en background dans l'API (thread asyncio)
- Poll la base selon l'intervalle configuré
- Respecte le mode configuré dans global_config

Modes de pipeline:
- MANUAL: Pas d'auto-sync, tout est déclenché par l'utilisateur
- SEMI_AUTO: Auto-sync B1 optionnel, utilisateur déclenche le traitement
- FULL_AUTO: Auto-sync B1, traitement automatique complet

v3.0 - 2025-12-13
"""

import asyncio
import logging
import json
import os
from datetime import datetime
from typing import Optional

from db import get_db, TaskStatus, PipelineMode

logger = logging.getLogger(__name__)


class PipelineOrchestratorV3:
    """
    Orchestrateur du pipeline B2 Prep (v3).

    Gère automatiquement les transitions entre étapes selon le mode:
    - MANUAL: Ne fait rien (tout est déclenché par l'utilisateur)
    - SEMI_AUTO: Auto-sync B1 optionnel, enchaîne Scan→Proxy après déclenchement utilisateur
    - FULL_AUTO: Auto-sync B1 + traitement automatique de toutes les tâches
    """

    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._poll_interval = 5  # secondes
        self._last_sync_time: Optional[datetime] = None
        self._db = None

    @property
    def db(self):
        """Lazy loading du DatabaseManager."""
        if self._db is None:
            self._db = get_db()
        return self._db

    async def start(self):
        """Démarre l'orchestrateur en background."""
        if self._running:
            logger.warning("Orchestrateur v3 déjà en cours d'exécution")
            return

        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("Pipeline Orchestrator v3 démarré")

    async def stop(self):
        """Arrête proprement l'orchestrateur."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Pipeline Orchestrator v3 arrêté")

    async def _poll_loop(self):
        """
        Boucle principale de l'orchestrateur.

        Toutes les N secondes:
        1. Vérifie le mode en base
        2. Watchdog: détecte les workers morts (v3.3.0)
        3. Si auto_sync_enabled: vérifie si sync B1 nécessaire
        4. Si mode AUTO: traite les tâches en attente
        """
        logger.info("Boucle d'orchestration v3 démarrée")

        # v3.3.0: Compteur pour watchdog (toutes les 6 itérations = 30s)
        watchdog_counter = 0
        WATCHDOG_INTERVAL = 6  # 6 * 5s = 30 secondes

        while self._running:
            try:
                # Récupérer la config
                config = self.db.queues.get_config()

                # v3.3.0: Watchdog - détection workers morts (toutes les 30s)
                watchdog_counter += 1
                if watchdog_counter >= WATCHDOG_INTERVAL:
                    watchdog_counter = 0
                    await self._check_dead_workers()

                # Vérifier la pause globale
                if config.global_pause:
                    await asyncio.sleep(self._poll_interval)
                    continue

                mode = config.pipeline_mode

                if mode == PipelineMode.MANUAL:
                    # Mode manuel: auto-compléter uniquement les tâches sans rushes
                    # (l'utilisateur ne peut rien faire sur ces tâches de toute façon)
                    await self._auto_complete_empty_tasks()

                elif mode == PipelineMode.FULL_AUTO:
                    # Mode full auto: sync B1 + traitement automatique
                    await self._handle_full_auto(config)

                elif mode == PipelineMode.SEMI_AUTO:
                    # Mode semi-auto: sync B1 optionnel + enchaînement après scan
                    await self._handle_semi_auto(config)

            except Exception as e:
                logger.error(f"Erreur dans la boucle d'orchestration v3: {e}")

            # Attendre avant le prochain poll
            await asyncio.sleep(self._poll_interval)

    async def _handle_full_auto(self, config):
        """
        Gère le mode FULL_AUTO.

        1. Sync B1 selon l'intervalle configuré (si enabled)
        2. Passe les tâches READY → SCANNING (respect max_concurrent)
        3. Passe les tâches SCANNED → QUEUED ou DONE
        """
        # 1. Sync B1 si nécessaire
        await self._maybe_sync_from_b1(config)

        # 2. Traiter les tâches READY → SCANNING
        await self._process_ready_to_scanning(config)

        # 3. Traiter les tâches SCANNED → QUEUED ou DONE
        await self._process_scanned_tasks()

    async def _handle_semi_auto(self, config):
        """
        Gère le mode SEMI_AUTO.

        En semi-auto:
        - Sync B1 automatique si activé (pour récupérer les nouveaux jobs)
        - L'utilisateur déclenche le traitement via le bouton "Traiter"
        - L'orchestrateur enchaîne automatiquement après le scan

        Donc on traite seulement:
        - Sync B1 (si enabled)
        - Les tâches SCANNED (pour enchaîner vers QUEUED)
        """
        # 1. Sync B1 si nécessaire
        await self._maybe_sync_from_b1(config)

        # 2. Traiter les tâches SCANNED
        await self._process_scanned_tasks()

    async def _maybe_sync_from_b1(self, config):
        """
        Effectue la synchronisation B1 si:
        - auto_sync_enabled est True
        - L'intervalle depuis le dernier sync est écoulé
        """
        if not config.auto_sync_enabled:
            return

        now = datetime.now()
        should_sync = False

        if self._last_sync_time is None:
            should_sync = True
        else:
            elapsed = (now - self._last_sync_time).total_seconds()
            should_sync = elapsed >= config.auto_sync_interval_seconds

        if should_sync:
            await self._sync_from_b1()
            self._last_sync_time = now

            # Mettre à jour le timestamp en base
            self.db.queues.update_config(
                last_auto_sync=now.isoformat()
            )

    async def _sync_from_b1(self):
        """
        Synchronise depuis B1.

        Essaie d'abord l'API B1, puis fallback sur tasks.json si nécessaire.
        """
        try:
            from brique1_sync_v3 import sync_all_verified_jobs, check_backup_api_health

            # Vérifier si B1 est accessible
            health = await check_backup_api_health()

            if health.get("available"):
                # Sync via API
                report = await sync_all_verified_jobs()
                if report.get("tasks_created", 0) > 0:
                    logger.info(f"Auto-sync B1: {report['tasks_created']} nouvelles tâches")
            else:
                # Fallback: tasks.json
                logger.warning(
                    f"API B1 non disponible: {health.get('error')}, "
                    "tentative fallback tasks.json"
                )
                await self._sync_from_tasks_json()

        except Exception as e:
            logger.error(f"Erreur sync B1: {e}")

    async def _sync_from_tasks_json(self):
        """
        Fallback: sync depuis le fichier tasks.json partagé.

        Ce fichier est écrit par B1 et lu par B2 en fallback.
        """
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

            from brique1_sync_v3 import sync_job_to_task

            for job in jobs:
                if job.get("status") == "VERIFIED_OK":
                    task_id = sync_job_to_task(job)
                    if task_id:
                        created += 1

            if created > 0:
                logger.info(f"Sync tasks.json: {created} nouvelles tâches créées")

        except Exception as e:
            logger.error(f"Erreur lecture tasks.json: {e}")

    async def _process_ready_to_scanning(self, config):
        """
        Passe les tâches READY → SCANNING (mode FULL_AUTO uniquement).

        Respecte la limite de scans concurrents.
        """
        # Récupérer les tâches en cours de scan
        scanning_count = self.db.tasks.count_tasks_by_status(TaskStatus.SCANNING)
        max_concurrent = 3  # TODO: rendre configurable

        if scanning_count >= max_concurrent:
            return

        # Nombre de slots disponibles
        available_slots = max_concurrent - scanning_count

        # Récupérer les tâches READY triées par priorité (v4.1)
        tasks = self.db.tasks.get_tasks_by_status(TaskStatus.READY, limit=available_slots, order_by_priority=True)

        for task in tasks:
            self.db.tasks.update_status(task.id, TaskStatus.SCANNING)
            logger.info(f"[FULL_AUTO] Tâche {task.id} → SCANNING")

    async def _process_scanned_tasks(self):
        """
        Traite les tâches après scan:
        1. Organise les photos/sons (copie vers PHOTOS/ et SOUNDS/)
        2. Si files_video_master > 0 → met en queue pour proxy (QUEUED)
        3. Si files_video_master = 0 → DONE directement
        """
        # Récupérer les tâches SCANNED
        tasks = self.db.tasks.get_tasks_by_status(TaskStatus.SCANNED)

        for task in tasks:
            # Etape 1: Organiser photos et sons (si presents)
            if task.files_photo > 0 or task.files_audio > 0:
                try:
                    from organizer_service import organize_task_files
                    result = organize_task_files(task.id)
                    logger.info(
                        f"[Task {task.id}] Organisation: "
                        f"{result.photos_organized}/{result.photos_total} photos, "
                        f"{result.sounds_organized}/{result.sounds_total} sons"
                    )
                except Exception as e:
                    logger.error(f"[Task {task.id}] Erreur organisation: {e}")

            # Etape 2: Traiter les videos
            if task.files_video_master == 0:
                # Pas de rushes à traiter → DONE
                self.db.tasks.update_status(task.id, TaskStatus.DONE)
                logger.info(f"Tâche {task.id} → DONE (aucun rush master)")
            else:
                # Mettre en queue pour génération proxy
                try:
                    queue_count = self.db.queue_task_files(task.id)
                    if queue_count > 0:
                        self.db.tasks.update_status(task.id, TaskStatus.QUEUED)
                        logger.info(
                            f"Tâche {task.id} → QUEUED "
                            f"({task.files_video_master} rushes, {queue_count} en queue)"
                        )
                    else:
                        # Tous les proxies existent déjà
                        self.db.tasks.update_status(task.id, TaskStatus.DONE)
                        logger.info(f"Tâche {task.id} → DONE (proxies existants)")
                except Exception as e:
                    logger.error(f"[Task {task.id}] Erreur queue_task_files: {e}")
                    # Continuer avec les autres tâches sans bloquer la boucle

    async def _auto_complete_empty_tasks(self):
        """
        Auto-complète les tâches SCANNED sans rushes vidéo.

        Utilisé en mode MANUAL pour éviter que les tâches sans rushes
        restent bloquées (l'utilisateur ne peut rien faire dessus).

        Organise aussi les photos/sons si présents.
        """
        tasks = self.db.tasks.get_tasks_by_status(TaskStatus.SCANNED)

        for task in tasks:
            # Ne traiter que les tâches SANS rushes vidéo
            if task.files_video_master > 0:
                continue

            # Organiser photos et sons si présents
            if task.files_photo > 0 or task.files_audio > 0:
                try:
                    from organizer_service import organize_task_files
                    result = organize_task_files(task.id)
                    logger.info(
                        f"[MANUAL] Task {task.id} organisation: "
                        f"{result.photos_organized} photos, {result.sounds_organized} sons"
                    )
                except Exception as e:
                    logger.error(f"[MANUAL] Task {task.id} erreur organisation: {e}")

            # Passer à DONE (aucun rush à traiter)
            self.db.tasks.update_status(task.id, TaskStatus.DONE)
            logger.info(f"[MANUAL] Tâche {task.id} → DONE (aucun rush master)")

    def force_sync_now(self):
        """Force une synchronisation B1 au prochain poll."""
        self._last_sync_time = None
        logger.info("Sync B1 forcée au prochain poll")

    # =========================================================================
    # WATCHDOG - Détection workers morts (v3.3.0)
    # =========================================================================

    async def _check_dead_workers(self):
        """
        Détecte les workers avec heartbeat expiré (> 2 minutes).

        Appelé périodiquement par la boucle principale (toutes les 30s).
        Libère les workers morts et reset leurs tâches.
        """
        try:
            result = self.db.queues.check_dead_workers(heartbeat_timeout_seconds=120)

            if result["tasks_reset"] > 0:
                logger.warning(
                    f"⚠️ [WATCHDOG] {result['tasks_reset']} worker(s) mort(s) détecté(s): "
                    f"proxy={len(result['dead_proxy_workers'])}, "
                    f"scan={len(result['dead_scan_workers'])}"
                )

                # Reset les tâches PROXYING vers QUEUED
                for dead in result["dead_proxy_workers"]:
                    task_id = dead["task_id"]
                    try:
                        self.db.tasks.update_status(task_id, TaskStatus.QUEUED)
                        self.db.tasks.set_assigned_worker(task_id, None)
                        logger.info(f"[WATCHDOG] Task {task_id} reset PROXYING → QUEUED")
                    except Exception as e:
                        logger.error(f"[WATCHDOG] Erreur reset task {task_id}: {e}")

                # Reset les tâches SCANNING vers READY
                for dead in result["dead_scan_workers"]:
                    task_id = dead["task_id"]
                    try:
                        self.db.tasks.update_status(task_id, TaskStatus.READY)
                        logger.info(f"[WATCHDOG] Task {task_id} reset SCANNING → READY")
                    except Exception as e:
                        logger.error(f"[WATCHDOG] Erreur reset task {task_id}: {e}")

        except Exception as e:
            logger.error(f"[WATCHDOG] Erreur check_dead_workers: {e}")


# Instance globale de l'orchestrateur
_orchestrator: Optional[PipelineOrchestratorV3] = None


def get_orchestrator() -> PipelineOrchestratorV3:
    """Récupère l'instance globale de l'orchestrateur v3."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = PipelineOrchestratorV3()
    return _orchestrator


async def start_orchestrator():
    """Démarre l'orchestrateur (appelé au startup de l'API)."""
    orchestrator = get_orchestrator()
    await orchestrator.start()


async def stop_orchestrator():
    """Arrête l'orchestrateur (appelé au shutdown de l'API)."""
    orchestrator = get_orchestrator()
    await orchestrator.stop()
