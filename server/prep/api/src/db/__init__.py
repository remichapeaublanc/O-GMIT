"""
O-GMIT B2 Prep - Database Manager
=================================
Point d'entrée unifié pour les 3 bases de données.

Architecture:
    prep_tasks.db   - Tâches importées depuis B1
    prep_queues.db  - Queues de fichiers et état des workers
    prep_files.db   - Index fichiers et proxies

Version: 1.0.0
Date: 2025-12-13
"""

import logging
from pathlib import Path
from typing import Optional

from .prep_tasks import PrepTasksDB
from .prep_queues import PrepQueuesDB
from .prep_files import PrepFilesDB

# Réexporter les modèles pour un accès facile
from .models import (
    # Enums
    TaskStatus,
    FileClassification,
    WorkerStatus,
    ProxyStatus,
    PipelineMode,
    SymbioteType,
    # Dataclasses
    Task,
    File,
    Proxy,
    Worker,
    GlobalConfig,
    FFmpegProfile,
    TaskHistory,
)

logger = logging.getLogger(__name__)


# =============================================================================
# v4.0: Helper pour déterminer le pipeline type
# =============================================================================

def determine_pipeline_type(
    codec_name: Optional[str],
    pix_fmt: Optional[str],
    bit_depth: Optional[int]
) -> tuple:
    """
    Détermine le type de pipeline d'encodage optimal pour un fichier vidéo.

    v4.0 Worker Strategy:
    - GPU: Codecs supportés par VAAPI decode (hevc, h264 8-bit, vp9, av1)
    - HYBRID: Codecs nécessitant décodage CPU (h264 10-bit/4:2:2, prores, dnxhd, etc.)

    Returns:
        Tuple[pipeline_type, codec_source]
    """
    if not codec_name:
        return "GPU", "unknown"

    codec = codec_name.lower()
    pix = (pix_fmt or "").lower()

    # Codecs avec décodage GPU VAAPI supporté
    gpu_decode_codecs = ['hevc', 'h265', 'vp9', 'av1']

    # H264: dépend du format pixel et bit depth
    if codec in ['h264', 'avc', 'avc1']:
        is_422 = '422' in pix
        is_10bit = bit_depth == 10 or '10' in pix

        if is_422 or is_10bit:
            codec_source = "h264_10bit" if is_10bit else "h264_422"
            return "HYBRID", codec_source
        else:
            return "GPU", "h264_8bit"

    # HEVC/H265: généralement supporté par VAAPI
    if codec in gpu_decode_codecs:
        return "GPU", codec

    # ProRes: décodage CPU uniquement
    if 'prores' in codec:
        return "HYBRID", "prores"

    # DNxHD/DNxHR: décodage CPU uniquement
    if 'dnx' in codec:
        return "HYBRID", "dnxhd"

    # XAVC: généralement H264 4:2:2 10-bit
    if 'xavc' in codec:
        return "HYBRID", "xavc"

    # Codecs exotiques ou inconnus → HYBRID par défaut (plus sûr)
    if codec not in gpu_decode_codecs:
        return "HYBRID", codec

    return "GPU", codec


class DatabaseManager:
    """
    Gestionnaire centralisé des 3 bases de données B2 Prep.

    Usage:
        db = DatabaseManager()  # Utilise les chemins par défaut
        db = DatabaseManager(data_dir="/custom/path")  # Chemin personnalisé

        # Accès aux bases individuelles
        task = db.tasks.get_task(1)
        config = db.queues.get_config()
        files = db.files.get_video_masters(task_id)

        # Ou via les raccourcis
        task = db.get_task(1)
    """

    def __init__(self, data_dir: Optional[str] = None):
        """
        Initialise les connexions aux 3 bases.

        Args:
            data_dir: Répertoire contenant les bases. Si None, utilise config.py
        """
        if data_dir is None:
            # Import différé pour éviter import circulaire
            from config import get_prep_config
            data_dir = get_prep_config().data_dir
        self.data_dir = Path(data_dir)

        # S'assurer que le répertoire existe
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Chemins des bases
        self.tasks_db_path = self.data_dir / "prep_tasks.db"
        self.queues_db_path = self.data_dir / "prep_queues.db"
        self.files_db_path = self.data_dir / "prep_files.db"

        # Initialiser les gestionnaires
        self._tasks: Optional[PrepTasksDB] = None
        self._queues: Optional[PrepQueuesDB] = None
        self._files: Optional[PrepFilesDB] = None

        logger.info(f"DatabaseManager initialized with data_dir: {self.data_dir}")

    @property
    def tasks(self) -> PrepTasksDB:
        """Accès à la base des tâches."""
        if self._tasks is None:
            self._tasks = PrepTasksDB(str(self.tasks_db_path))
        return self._tasks

    @property
    def queues(self) -> PrepQueuesDB:
        """Accès à la base des queues."""
        if self._queues is None:
            self._queues = PrepQueuesDB(str(self.queues_db_path))
        return self._queues

    @property
    def files(self) -> PrepFilesDB:
        """Accès à la base des fichiers."""
        if self._files is None:
            self._files = PrepFilesDB(str(self.files_db_path))
        return self._files

    # =========================================================================
    # RACCOURCIS TÂCHES
    # =========================================================================

    def get_task(self, task_id: int) -> Optional[Task]:
        """Raccourci vers tasks.get_task()"""
        return self.tasks.get_task(task_id)

    def get_all_tasks(self) -> list:
        """Raccourci vers tasks.get_all_tasks()"""
        return self.tasks.get_all_tasks()

    def create_task(self, **kwargs) -> int:
        """Raccourci vers tasks.create_task()"""
        return self.tasks.create_task(**kwargs)

    def update_task_status(self, task_id: int, status: TaskStatus, **kwargs) -> bool:
        """Raccourci vers tasks.update_status()"""
        return self.tasks.update_status(task_id, status, **kwargs)

    # =========================================================================
    # RACCOURCIS CONFIG
    # =========================================================================

    def get_config(self) -> GlobalConfig:
        """Raccourci vers queues.get_config()"""
        return self.queues.get_config()

    def set_pipeline_mode(self, mode: PipelineMode) -> GlobalConfig:
        """Raccourci vers queues.set_pipeline_mode()"""
        return self.queues.set_pipeline_mode(mode)

    def get_workers_summary(self) -> dict:
        """Raccourci vers queues.get_workers_summary()"""
        return self.queues.get_workers_summary()

    # =========================================================================
    # RACCOURCIS FICHIERS
    # =========================================================================

    def get_video_masters(self, task_id: int) -> list:
        """Raccourci vers files.get_video_masters()"""
        return self.files.get_video_masters(task_id)

    def get_proxies_by_task(self, task_id: int) -> list:
        """Raccourci vers files.get_proxies_by_task()"""
        return self.files.get_proxies_by_task(task_id)

    # =========================================================================
    # OPÉRATIONS COMBINÉES
    # =========================================================================

    def claim_task_for_worker(self, worker_id: int) -> Optional[Task]:
        """
        Réclame une tâche pour un worker (opération atomique combinée).

        v4.0: Filtre les tâches par type de pipeline selon la spécialisation du worker.

        1. Vérifie que le worker est disponible
        2. Réclame atomiquement la prochaine tâche QUEUED du bon type
        3. Met à jour l'état du worker

        Returns:
            La tâche assignée ou None
        """
        # Vérifier le worker
        worker = self.queues.get_worker(worker_id)
        if not worker or not worker.enabled or worker.paused:
            return None

        # Vérifier pas de pause globale
        if not self.queues.should_process():
            return None

        # Vérifier que le worker n'a pas déjà une tâche
        if worker.current_task_id is not None:
            logger.warning(f"Worker {worker_id} already has task {worker.current_task_id}")
            return None

        # v4.0: Claim atomique avec filtre pipeline
        # Worker spécialisé → uniquement tâches de son type
        task = self.tasks.claim_next_task(worker_id, worker.preferred_pipeline)

        if task:
            # Mettre à jour l'état du worker
            self.queues.set_worker_current_task(
                worker_id,
                task.id,
                file_name=f"Task {task.id}"
            )
            logger.info(
                f"Worker {worker_id} ({worker.preferred_pipeline}) claimed task {task.id} "
                f"({task.dominant_pipeline_type})"
            )

        return task

    def release_task_from_worker(self, worker_id: int, task_id: int, error: Optional[str] = None):
        """
        Libère une tâche d'un worker.

        Args:
            worker_id: ID du worker
            task_id: ID de la tâche
            error: Message d'erreur si échec
        """
        if error:
            # En cas d'erreur, remettre la tâche en queue
            self.tasks.release_from_worker(task_id, worker_id)
            self.queues.set_worker_error(worker_id, error)
        else:
            # Tâche terminée normalement
            self.tasks.complete_proxy(task_id)

        # Libérer le worker
        self.queues.clear_worker_task(worker_id)

    def queue_task_files(self, task_id: int, profile_id: Optional[str] = None) -> int:
        """
        Met en queue tous les fichiers VIDEO_MASTER d'une tâche.

        v4.0: Calcule aussi le dominant_pipeline_type de la tâche.

        Returns:
            Nombre de fichiers ajoutés à la queue
        """
        if profile_id is None:
            config = self.queues.get_config()
            profile_id = config.active_ffmpeg_profile

        # Récupérer les vidéos master
        videos = self.files.get_video_masters(task_id)

        count = 0
        has_hybrid = False  # v4.0: Tracker si au moins un fichier HYBRID

        for video in videos:
            # Créer l'entrée proxy si elle n'existe pas
            existing = self.files.get_proxy_by_file(video.id, profile_id)
            if existing and existing.status in (ProxyStatus.DONE, ProxyStatus.GENERATING):
                continue

            if not existing:
                # Déterminer le chemin du proxy
                proxy_filename = f"{Path(video.filename).stem}_proxy.mov"
                proxy_dir = Path(video.absolute_path).parent / "SUB"
                proxy_path = str(proxy_dir / proxy_filename)

                proxy_id = self.files.create_proxy(
                    file_id=video.id,
                    task_id=task_id,
                    proxy_filename=proxy_filename,
                    proxy_path=proxy_path,
                    ffmpeg_profile_id=profile_id,
                    source_hash=video.file_hash
                )
            else:
                proxy_id = existing.id

            # v4.0: Déterminer le pipeline type et codec source
            pipeline_type, codec_source = determine_pipeline_type(
                video.codec_name,
                video.pix_fmt,
                video.bit_depth
            )
            duration_seconds = video.duration_ms / 1000.0 if video.duration_ms else None

            # v4.0: Si un fichier est HYBRID, la tâche devient HYBRID
            if pipeline_type == "HYBRID":
                has_hybrid = True

            # Ajouter à la queue avec les infos v4.0
            self.queues.add_to_queue(
                task_id=task_id,
                file_id=video.id,
                pipeline_type=pipeline_type,
                codec_source=codec_source,
                duration_seconds=duration_seconds
            )
            count += 1

        # v4.0: Mettre à jour le pipeline dominant de la tâche
        dominant_pipeline = "HYBRID" if has_hybrid else "GPU"
        self.tasks.set_dominant_pipeline(task_id, dominant_pipeline)

        logger.info(f"Queued {count} files for task {task_id} (pipeline={dominant_pipeline})")
        return count

    def get_combined_stats(self) -> dict:
        """Retourne des statistiques combinées des 3 bases."""
        # Récupérer le résumé workers
        workers_summary = self.queues.get_workers_summary()

        # Calculer le vrai nombre de fichiers en attente:
        # = fichiers éligibles au proxy (from tasks) - fichiers en cours (from queues)
        files_awaiting = self.tasks.get_files_awaiting_proxy()
        processing_count = self.queues.get_processing_count()
        queue_pending_correct = max(0, files_awaiting - processing_count)

        # Remplacer queue_pending par le calcul correct
        workers_summary["queue_pending"] = queue_pending_correct

        return {
            "tasks": self.tasks.get_stats(),
            "config": {
                "pipeline_mode": self.queues.get_config().pipeline_mode.value,
                "global_pause": self.queues.get_config().global_pause,
                "active_workers": self.queues.get_config().active_workers_count,
            },
            "workers": workers_summary,
            "files": self.files.get_global_stats(),
            "queue": {
                "pending": queue_pending_correct,
                "processing": processing_count,
                "stats": self.queues.get_queue_stats(),
            },
        }


# Instance globale (singleton)
_db_instance: Optional[DatabaseManager] = None


def get_db(data_dir: Optional[str] = None) -> DatabaseManager:
    """
    Retourne l'instance singleton du DatabaseManager.

    Args:
        data_dir: Répertoire des données (ignoré si instance existe déjà)

    Returns:
        Instance de DatabaseManager
    """
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseManager(data_dir)
    return _db_instance


def reset_db():
    """Réinitialise l'instance singleton (pour les tests)."""
    global _db_instance
    _db_instance = None


# Export public
__all__ = [
    # Classes principales
    "DatabaseManager",
    "PrepTasksDB",
    "PrepQueuesDB",
    "PrepFilesDB",
    # Fonctions
    "get_db",
    "reset_db",
    # Enums
    "TaskStatus",
    "FileClassification",
    "WorkerStatus",
    "ProxyStatus",
    "PipelineMode",
    "SymbioteType",
    # Dataclasses
    "Task",
    "File",
    "Proxy",
    "Worker",
    "GlobalConfig",
    "FFmpegProfile",
    "TaskHistory",
]
