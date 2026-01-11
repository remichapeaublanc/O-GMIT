"""
O-GMIT B2 Prep - Queues Database
================================
Gestion des files d'attente et des workers.

Version: 1.0.0
Date: 2025-12-13
"""

import sqlite3
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from .models import (
    Worker, WorkerStatus, GlobalConfig, FFmpegProfile, PipelineMode,
    WorkerMeta, WorkerMetaStatus,
    worker_from_row, config_from_row, profile_from_row, worker_meta_from_row
)

logger = logging.getLogger(__name__)

# v4.0: Constante pour tri SJF - fichiers sans durée vont à la fin
DURATION_UNKNOWN_FALLBACK = 999999


class PrepQueuesDB:
    """
    Gestionnaire de la base prep_queues.db.

    Responsabilités:
    - Gestion de la file_queue (fichiers à traiter)
    - État des workers
    - Configuration globale
    - Profils FFmpeg
    """

    def __init__(self, db_path: str):
        """
        Initialise la connexion à la base.

        Args:
            db_path: Chemin vers prep_queues.db
        """
        self.db_path = Path(db_path)
        self._ensure_schema()

    def _get_conn(self) -> sqlite3.Connection:
        """Retourne une connexion avec row_factory."""
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _ensure_schema(self):
        """Crée les tables si elles n'existent pas."""
        schema_path = Path(__file__).parent / "schema" / "prep_queues.sql"
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema not found: {schema_path}")

        with open(schema_path, "r") as f:
            schema_sql = f.read()

        with self._get_conn() as conn:
            conn.executescript(schema_sql)
            conn.commit()

    # =========================================================================
    # CONFIGURATION GLOBALE
    # =========================================================================

    def get_config(self) -> GlobalConfig:
        """Récupère la configuration globale."""
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM global_config WHERE id = 1").fetchone()
            return config_from_row(dict(row)) if row else GlobalConfig()

    def update_config(self, **kwargs) -> GlobalConfig:
        """
        Met à jour la configuration globale.

        Args:
            **kwargs: Champs à mettre à jour
                - pipeline_mode: PipelineMode
                - global_pause: bool
                - active_workers_count: int
                - active_ffmpeg_profile: str
                - auto_sync_enabled: bool
                - auto_sync_interval_seconds: int
                - last_auto_sync: str (ISO timestamp)

        Returns:
            Configuration mise à jour
        """
        valid_fields = {
            "pipeline_mode", "global_pause", "active_workers_count",
            "active_ffmpeg_profile", "auto_sync_enabled", "auto_sync_interval_seconds",
            "last_auto_sync"
        }

        updates = {k: v for k, v in kwargs.items() if k in valid_fields}
        if not updates:
            return self.get_config()

        # Convertir PipelineMode en string si nécessaire
        if "pipeline_mode" in updates and isinstance(updates["pipeline_mode"], PipelineMode):
            updates["pipeline_mode"] = updates["pipeline_mode"].value

        # Convertir bool en int
        if "global_pause" in updates:
            updates["global_pause"] = 1 if updates["global_pause"] else 0
        if "auto_sync_enabled" in updates:
            updates["auto_sync_enabled"] = 1 if updates["auto_sync_enabled"] else 0

        with self._get_conn() as conn:
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            values = list(updates.values())

            conn.execute(
                f"UPDATE global_config SET {set_clause} WHERE id = 1",
                values
            )
            conn.commit()

        logger.info(f"Config updated: {updates}")
        return self.get_config()

    def set_pipeline_mode(self, mode: PipelineMode) -> GlobalConfig:
        """
        Change le mode du pipeline.

        Comportement de chaque mode:
        - MANUAL: Pas d'auto-sync, tout manuel
        - SEMI_AUTO: Auto-sync B1, mais l'utilisateur déclenche le traitement
        - FULL_AUTO: Auto-sync B1 + traitement automatique complet
        """
        if mode == PipelineMode.FULL_AUTO:
            return self.update_config(pipeline_mode=mode, auto_sync_enabled=True)
        elif mode == PipelineMode.SEMI_AUTO:
            # SEMI_AUTO: auto-import depuis B1, mais pas de démarrage auto des tâches
            return self.update_config(pipeline_mode=mode, auto_sync_enabled=True)
        else:
            # MANUAL: tout est désactivé
            return self.update_config(pipeline_mode=mode, auto_sync_enabled=False)

    def set_global_pause(self, paused: bool) -> GlobalConfig:
        """Active/désactive la pause globale."""
        return self.update_config(global_pause=paused)

    def set_active_workers_count(self, count: int) -> GlobalConfig:
        """Définit le nombre de workers actifs (1-3)."""
        count = max(1, min(3, count))  # Clamp entre 1 et 3
        config = self.update_config(active_workers_count=count)

        # Activer/désactiver les workers correspondants
        self._sync_workers_enabled(count)

        return config

    def _sync_workers_enabled(self, active_count: int):
        """Synchronise l'état enabled des workers avec le count."""
        with self._get_conn() as conn:
            for worker_id in range(1, 4):
                enabled = 1 if worker_id <= active_count else 0
                new_status = "STANDBY" if enabled else "DISABLED"

                # Ne pas toucher au statut si worker en cours de travail
                conn.execute(
                    """
                    UPDATE workers_state
                    SET enabled = ?,
                        status = CASE
                            WHEN ? = 0 THEN 'DISABLED'
                            WHEN status = 'DISABLED' THEN 'STANDBY'
                            ELSE status
                        END
                    WHERE id = ?
                    """,
                    (enabled, enabled, worker_id)
                )
            conn.commit()

    # =========================================================================
    # WORKERS
    # =========================================================================

    def get_worker(self, worker_id: int) -> Optional[Worker]:
        """Récupère l'état d'un worker."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM workers_state WHERE id = ?", (worker_id,)
            ).fetchone()
            return worker_from_row(dict(row)) if row else None

    def get_all_workers(self) -> List[Worker]:
        """Récupère tous les workers."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM workers_state ORDER BY id"
            ).fetchall()
            return [worker_from_row(dict(row)) for row in rows]

    def get_enabled_workers(self) -> List[Worker]:
        """Récupère les workers activés."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM workers_state WHERE enabled = 1 ORDER BY id"
            ).fetchall()
            return [worker_from_row(dict(row)) for row in rows]

    def update_worker_status(self, worker_id: int, status: WorkerStatus) -> bool:
        """Met à jour le statut d'un worker."""
        with self._get_conn() as conn:
            result = conn.execute(
                "UPDATE workers_state SET status = ? WHERE id = ?",
                (status.value, worker_id)
            )
            conn.commit()
            return result.rowcount > 0

    def set_worker_current_task(
        self,
        worker_id: int,
        task_id: Optional[int],
        file_id: Optional[int] = None,
        file_name: Optional[str] = None
    ) -> bool:
        """Définit la tâche en cours d'un worker."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            status = WorkerStatus.WORKING.value if task_id else WorkerStatus.STANDBY.value

            result = conn.execute(
                """
                UPDATE workers_state SET
                    current_task_id = ?,
                    current_file_id = ?,
                    current_file_name = ?,
                    status = ?,
                    started_at = CASE WHEN ? IS NOT NULL THEN ? ELSE NULL END
                WHERE id = ? AND enabled = 1
                """,
                (task_id, file_id, file_name, status, task_id, now, worker_id)
            )
            conn.commit()
            return result.rowcount > 0

    def update_worker_progress(
        self,
        worker_id: int,
        percent: float,
        speed: float,
        eta_seconds: int
    ):
        """Met à jour la progression d'encodage d'un worker."""
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE workers_state SET
                    encoding_percent = ?,
                    encoding_speed = ?,
                    encoding_eta_seconds = ?
                WHERE id = ?
                """,
                (percent, speed, eta_seconds, worker_id)
            )
            conn.commit()

    def worker_heartbeat(self, worker_id: int, ffmpeg_pid: Optional[int] = None):
        """Enregistre un heartbeat de worker."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            if ffmpeg_pid is not None:
                conn.execute(
                    """
                    UPDATE workers_state SET
                        last_heartbeat = ?,
                        ffmpeg_pid = ?
                    WHERE id = ?
                    """,
                    (now, ffmpeg_pid, worker_id)
                )
            else:
                conn.execute(
                    "UPDATE workers_state SET last_heartbeat = ? WHERE id = ?",
                    (now, worker_id)
                )
            conn.commit()

    def pause_worker(self, worker_id: int) -> bool:
        """Met un worker en pause individuelle."""
        with self._get_conn() as conn:
            result = conn.execute(
                """
                UPDATE workers_state
                SET paused = 1, status = 'PAUSED'
                WHERE id = ? AND enabled = 1
                """,
                (worker_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def resume_worker(self, worker_id: int) -> bool:
        """Reprend un worker en pause."""
        with self._get_conn() as conn:
            result = conn.execute(
                """
                UPDATE workers_state
                SET paused = 0,
                    status = CASE
                        WHEN current_task_id IS NOT NULL THEN 'WORKING'
                        ELSE 'STANDBY'
                    END
                WHERE id = ? AND enabled = 1 AND paused = 1
                """,
                (worker_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def disable_worker(self, worker_id: int) -> bool:
        """Désactive complètement un worker (enabled=0, status=DISABLED)."""
        with self._get_conn() as conn:
            result = conn.execute(
                """
                UPDATE workers_state
                SET enabled = 0, paused = 0, status = 'DISABLED'
                WHERE id = ?
                """,
                (worker_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def enable_worker(self, worker_id: int) -> bool:
        """Réactive un worker désactivé (enabled=1, status=STANDBY)."""
        with self._get_conn() as conn:
            result = conn.execute(
                """
                UPDATE workers_state
                SET enabled = 1, status = 'STANDBY'
                WHERE id = ? AND enabled = 0
                """,
                (worker_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def clear_worker_task(self, worker_id: int):
        """Libère un worker de sa tâche actuelle."""
        with self._get_conn() as conn:
            # v4.1: Respecter le flag enabled - un worker disabled reste DISABLED
            conn.execute(
                """
                UPDATE workers_state SET
                    current_task_id = NULL,
                    current_file_id = NULL,
                    current_file_name = NULL,
                    encoding_percent = 0,
                    encoding_speed = 0,
                    encoding_eta_seconds = 0,
                    ffmpeg_pid = NULL,
                    status = CASE
                        WHEN enabled = 0 THEN 'DISABLED'
                        WHEN paused = 1 THEN 'PAUSED'
                        ELSE 'STANDBY'
                    END
                WHERE id = ?
                """,
                (worker_id,)
            )
            conn.commit()

    def increment_worker_stats(
        self,
        worker_id: int,
        files_processed: int = 0,
        files_failed: int = 0,
        processing_time_ms: int = 0
    ):
        """Incrémente les stats d'un worker."""
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE workers_state SET
                    files_processed = files_processed + ?,
                    files_failed = files_failed + ?,
                    total_processing_time_ms = total_processing_time_ms + ?
                WHERE id = ?
                """,
                (files_processed, files_failed, processing_time_ms, worker_id)
            )
            conn.commit()

    def set_worker_error(self, worker_id: int, error: str):
        """Enregistre une erreur sur un worker."""
        with self._get_conn() as conn:
            conn.execute(
                "UPDATE workers_state SET last_error = ? WHERE id = ?",
                (error, worker_id)
            )
            conn.commit()

    def set_worker_command(self, worker_id: int, command: str) -> bool:
        """
        Définit une commande en attente pour un worker.

        Args:
            worker_id: ID du worker (1, 2, ou 3)
            command: Commande à exécuter (PAUSE, RESUME, KILL)

        Returns:
            True si la commande a été enregistrée
        """
        if command not in ("PAUSE", "RESUME", "KILL"):
            logger.warning(f"Invalid command: {command}")
            return False

        with self._get_conn() as conn:
            result = conn.execute(
                "UPDATE workers_state SET pending_command = ? WHERE id = ?",
                (command, worker_id)
            )
            conn.commit()
            logger.info(f"Set command {command} for worker {worker_id}")
            return result.rowcount > 0

    def get_and_clear_worker_command(self, worker_id: int) -> Optional[str]:
        """
        Récupère et efface la commande en attente d'un worker.

        Cette opération est atomique pour éviter les race conditions.

        Returns:
            La commande si présente, None sinon
        """
        with self._get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT pending_command FROM workers_state WHERE id = ?",
                    (worker_id,)
                ).fetchone()

                command = row["pending_command"] if row else None

                if command:
                    conn.execute(
                        "UPDATE workers_state SET pending_command = NULL WHERE id = ?",
                        (worker_id,)
                    )
                    logger.info(f"Cleared command {command} for worker {worker_id}")

                conn.commit()
                return command
            except Exception as e:
                conn.rollback()
                logger.error(f"Failed to get/clear command: {e}")
                return None

    def clear_worker_command(self, worker_id: int):
        """Efface la commande en attente d'un worker."""
        with self._get_conn() as conn:
            conn.execute(
                "UPDATE workers_state SET pending_command = NULL WHERE id = ?",
                (worker_id,)
            )
            conn.commit()

    # =========================================================================
    # PROFILS FFMPEG
    # =========================================================================

    def get_active_profile(self) -> Optional[FFmpegProfile]:
        """Récupère le profil FFmpeg actif."""
        config = self.get_config()
        return self.get_profile(config.active_ffmpeg_profile)

    def get_profile(self, profile_id: str) -> Optional[FFmpegProfile]:
        """Récupère un profil FFmpeg par ID."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM ffmpeg_profiles WHERE id = ?", (profile_id,)
            ).fetchone()
            return profile_from_row(dict(row)) if row else None

    def get_all_profiles(self) -> List[FFmpegProfile]:
        """Récupère tous les profils FFmpeg."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM ffmpeg_profiles ORDER BY is_default DESC, name"
            ).fetchall()
            return [profile_from_row(dict(row)) for row in rows]

    def set_active_profile(self, profile_id: str) -> bool:
        """Définit le profil FFmpeg actif."""
        # Vérifier que le profil existe
        if not self.get_profile(profile_id):
            logger.warning(f"Profile not found: {profile_id}")
            return False

        self.update_config(active_ffmpeg_profile=profile_id)
        logger.info(f"Active FFmpeg profile set to: {profile_id}")
        return True

    def create_profile(self, profile: FFmpegProfile) -> bool:
        """Crée un nouveau profil FFmpeg."""
        with self._get_conn() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO ffmpeg_profiles (
                        id, name, description, resolution, codec, preset, crf,
                        tune, pix_fmt, audio_codec, audio_bitrate, container, is_default
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile.id, profile.name, profile.description,
                        profile.resolution, profile.codec, profile.preset, profile.crf,
                        profile.tune, profile.pix_fmt, profile.audio_codec,
                        profile.audio_bitrate, profile.container,
                        1 if profile.is_default else 0
                    )
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                logger.warning(f"Profile already exists: {profile.id}")
                return False

    # =========================================================================
    # FILE QUEUE
    # =========================================================================

    def add_to_queue(
        self,
        task_id: int,
        file_id: int,
        priority: int = 100,
        pipeline_type: str = "GPU",
        codec_source: Optional[str] = None,
        duration_seconds: Optional[float] = None
    ) -> int:
        """
        Ajoute un fichier à la queue.

        v4.0: Accepte pipeline_type, codec_source et duration_seconds pour
        la stratégie d'encodage et le tri SJF (Shortest Job First).
        """
        with self._get_conn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO file_queue (
                    task_id, file_id, priority, status,
                    pipeline_type, codec_source, duration_seconds
                )
                VALUES (?, ?, ?, 'PENDING', ?, ?, ?)
                """,
                (task_id, file_id, priority, pipeline_type, codec_source, duration_seconds)
            )
            conn.commit()
            return cursor.lastrowid

    def claim_next_file(self, worker_id: int, task_id: int) -> Optional[Dict]:
        """
        Réclame le prochain fichier de la queue pour une tâche donnée.

        v4.0: Implémente Shortest Job First (SJF) - fichiers triés par durée croissante.
        Les fichiers les plus courts sont traités en premier pour maximiser le débit.

        Returns:
            Dict avec file_id, queue_id, pipeline_type, duration_seconds, ou None
        """
        with self._get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")

            try:
                # v4.0: SJF - Tri par durée croissante (fichiers courts en premier)
                # COALESCE gère les fichiers sans durée (les met à la fin)
                row = conn.execute(
                    f"""
                    SELECT id, file_id, pipeline_type, duration_seconds, codec_source
                    FROM file_queue
                    WHERE task_id = ? AND status = 'PENDING'
                    ORDER BY
                        COALESCE(duration_seconds, {DURATION_UNKNOWN_FALLBACK}) ASC,
                        priority ASC,
                        created_at ASC
                    LIMIT 1
                    """,
                    (task_id,)
                ).fetchone()

                if not row:
                    conn.rollback()
                    return None

                queue_id = row["id"]
                file_id = row["file_id"]
                pipeline_type = row["pipeline_type"]
                duration_seconds = row["duration_seconds"]
                codec_source = row["codec_source"]
                now = datetime.utcnow().isoformat()

                conn.execute(
                    """
                    UPDATE file_queue SET
                        status = 'PROCESSING',
                        assigned_worker_id = ?,
                        assigned_at = ?,
                        started_at = ?
                    WHERE id = ?
                    """,
                    (worker_id, now, now, queue_id)
                )

                conn.commit()

                # v4.0: Retourne aussi pipeline_type et duration pour le worker
                return {
                    "queue_id": queue_id,
                    "file_id": file_id,
                    "pipeline_type": pipeline_type or "GPU",
                    "duration_seconds": duration_seconds,
                    "codec_source": codec_source
                }

            except Exception as e:
                conn.rollback()
                logger.error(f"Claim file failed: {e}")
                raise

    def complete_queue_item(
        self,
        queue_id: int,
        success: bool,
        error_message: Optional[str] = None
    ):
        """Marque un item de la queue comme terminé."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            status = "DONE" if success else "FAILED"

            conn.execute(
                """
                UPDATE file_queue SET
                    status = ?,
                    completed_at = ?,
                    error_message = ?
                WHERE id = ?
                """,
                (status, now, error_message, queue_id)
            )
            conn.commit()

    def complete_queue_by_file_id(
        self,
        file_id: int,
        success: bool,
        error_message: Optional[str] = None
    ) -> int:
        """
        Marque l'entrée de queue d'un fichier comme terminée.

        Recherche par file_id au lieu de queue_id pour permettre la mise à jour
        depuis /proxy/result qui ne reçoit pas le queue_id.

        Args:
            file_id: ID du fichier (dans prep_files.db)
            success: True si proxy généré avec succès
            error_message: Message d'erreur si échec

        Returns:
            Nombre d'entrées mises à jour (0 ou 1 normalement)
        """
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            status = "DONE" if success else "FAILED"

            # Mettre à jour uniquement les entrées PENDING ou PROCESSING
            # pour éviter de modifier des entrées déjà terminées
            cursor = conn.execute(
                """
                UPDATE file_queue SET
                    status = ?,
                    completed_at = ?,
                    error_message = ?
                WHERE file_id = ? AND status IN ('PENDING', 'PROCESSING')
                """,
                (status, now, error_message, file_id)
            )
            conn.commit()

            updated = cursor.rowcount
            if updated > 0:
                logger.debug(f"Queue entry for file {file_id} marked as {status}")
            return updated

    def skip_queue_item(self, queue_id: int, reason: str = "deduplicated"):
        """Marque un item comme ignoré."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            conn.execute(
                """
                UPDATE file_queue SET
                    status = 'SKIPPED',
                    completed_at = ?,
                    error_message = ?
                WHERE id = ?
                """,
                (now, reason, queue_id)
            )
            conn.commit()

    def get_queue_stats(self, task_id: Optional[int] = None) -> Dict[str, int]:
        """Retourne les stats de la queue."""
        with self._get_conn() as conn:
            if task_id:
                rows = conn.execute(
                    """
                    SELECT status, COUNT(*) as count
                    FROM file_queue
                    WHERE task_id = ?
                    GROUP BY status
                    """,
                    (task_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT status, COUNT(*) as count
                    FROM file_queue
                    GROUP BY status
                    """
                ).fetchall()

            return {row["status"]: row["count"] for row in rows}

    def get_pending_count(self, task_id: Optional[int] = None) -> int:
        """Retourne le nombre d'items en attente dans file_queue."""
        with self._get_conn() as conn:
            if task_id:
                row = conn.execute(
                    "SELECT COUNT(*) as count FROM file_queue WHERE task_id = ? AND status = 'PENDING'",
                    (task_id,)
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) as count FROM file_queue WHERE status = 'PENDING'"
                ).fetchone()
            return row["count"] if row else 0

    def get_processing_count(self) -> int:
        """Retourne le nombre de fichiers en cours de traitement (status PROCESSING)."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as count FROM file_queue WHERE status = 'PROCESSING'"
            ).fetchone()
            return row["count"] if row else 0

    def clear_task_queue(self, task_id: int):
        """Supprime les entrées de queue pour une tâche."""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM file_queue WHERE task_id = ?", (task_id,))
            conn.commit()

    def cleanup_failed_duplicates(self, task_id: int) -> int:
        """
        v4.1: Supprime les entrées FAILED en double dans file_queue.

        Quand une tâche est relancée avec "Relancer", de nouvelles entrées sont créées
        pour les fichiers échoués. Si le fichier réussit ensuite, l'ancienne entrée
        FAILED reste et fausse les comptages.

        Cette méthode supprime les entrées FAILED pour lesquelles il existe une entrée
        DONE plus récente pour le même file_id.

        Returns:
            Nombre d'entrées supprimées
        """
        with self._get_conn() as conn:
            # Trouver les entrées FAILED qui ont aussi une entrée DONE pour le même file_id
            result = conn.execute("""
                DELETE FROM file_queue
                WHERE id IN (
                    SELECT failed.id
                    FROM file_queue failed
                    INNER JOIN file_queue done ON failed.file_id = done.file_id
                        AND failed.task_id = done.task_id
                    WHERE failed.task_id = ?
                        AND failed.status = 'FAILED'
                        AND done.status = 'DONE'
                        AND done.id > failed.id
                )
            """, (task_id,))
            conn.commit()
            deleted = result.rowcount
            if deleted > 0:
                logger.info(f"[Queue] Cleaned up {deleted} duplicate FAILED entries for task {task_id}")
            return deleted

    # =========================================================================
    # WORKERS META (Scan)
    # =========================================================================

    def get_meta_worker(self, worker_id: int) -> Optional[WorkerMeta]:
        """Récupère l'état d'un worker-meta."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM workers_meta_state WHERE id = ?", (worker_id,)
            ).fetchone()
            return worker_meta_from_row(dict(row)) if row else None

    def get_all_meta_workers(self) -> List[WorkerMeta]:
        """Récupère tous les workers-meta."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM workers_meta_state ORDER BY id"
            ).fetchall()
            return [worker_meta_from_row(dict(row)) for row in rows]

    def meta_worker_heartbeat(self, worker_id: int) -> Optional[WorkerMeta]:
        """
        Enregistre un heartbeat de worker-meta.

        Returns:
            L'état du worker pour permettre les contrôles
        """
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            conn.execute(
                "UPDATE workers_meta_state SET last_heartbeat = ? WHERE id = ?",
                (now, worker_id)
            )
            conn.commit()
        return self.get_meta_worker(worker_id)

    def claim_scan_task(self, worker_id: int, task_id: int, folder_path: str) -> bool:
        """
        Un worker-meta réclame une tâche pour le scan.

        Utilise BEGIN IMMEDIATE pour éviter les race conditions.

        Args:
            worker_id: ID du worker-meta (1 ou 2)
            task_id: ID de la tâche à scanner
            folder_path: Chemin du dossier à scanner

        Returns:
            True si le claim a réussi
        """
        with self._get_conn() as conn:
            # BEGIN IMMEDIATE pour verrouiller immédiatement (évite race conditions)
            conn.execute("BEGIN IMMEDIATE")
            try:
                now = datetime.utcnow().isoformat()

                # Vérifier que le worker est enabled et disponible (dans la transaction)
                row = conn.execute(
                    "SELECT enabled, current_task_id FROM workers_meta_state WHERE id = ?",
                    (worker_id,)
                ).fetchone()

                if not row or not row["enabled"]:
                    conn.rollback()
                    return False
                if row["current_task_id"] is not None:
                    conn.rollback()
                    return False

                # Assigner la tâche au worker (atomique avec la vérification)
                result = conn.execute(
                    """
                    UPDATE workers_meta_state SET
                        current_task_id = ?,
                        current_folder = ?,
                        status = 'SCANNING',
                        started_at = ?
                    WHERE id = ? AND enabled = 1 AND current_task_id IS NULL
                    """,
                    (task_id, folder_path, now, worker_id)
                )

                if result.rowcount == 0:
                    conn.rollback()
                    return False

                conn.commit()
                return True

            except Exception as e:
                conn.rollback()
                logger.error(f"Error in claim_scan_task: {e}")
                return False

    def release_scan_task(
        self,
        worker_id: int,
        success: bool,
        files_found: int = 0,
        error: Optional[str] = None
    ) -> bool:
        """
        Un worker-meta libère sa tâche actuelle.

        Args:
            worker_id: ID du worker-meta
            success: True si le scan a réussi
            files_found: Nombre de fichiers trouvés
            error: Message d'erreur si échec

        Returns:
            True si la libération a réussi
        """
        worker = self.get_meta_worker(worker_id)
        if not worker or not worker.current_task_id:
            return False

        with self._get_conn() as conn:
            # Mettre à jour les stats
            if success:
                conn.execute(
                    """
                    UPDATE workers_meta_state SET
                        current_task_id = NULL,
                        current_folder = NULL,
                        status = CASE WHEN paused = 1 THEN 'PAUSED' ELSE 'STANDBY' END,
                        tasks_scanned = tasks_scanned + 1,
                        files_found = files_found + ?,
                        started_at = NULL
                    WHERE id = ?
                    """,
                    (files_found, worker_id)
                )
            else:
                conn.execute(
                    """
                    UPDATE workers_meta_state SET
                        current_task_id = NULL,
                        current_folder = NULL,
                        status = CASE WHEN paused = 1 THEN 'PAUSED' ELSE 'STANDBY' END,
                        scan_errors = scan_errors + 1,
                        last_error = ?,
                        started_at = NULL
                    WHERE id = ?
                    """,
                    (error, worker_id)
                )
            conn.commit()

        logger.info(f"Worker-meta {worker_id} released task (success={success})")
        return True

    def set_meta_worker_enabled(self, worker_id: int, enabled: bool) -> bool:
        """Active/désactive un worker-meta."""
        with self._get_conn() as conn:
            status = "STANDBY" if enabled else "DISABLED"
            result = conn.execute(
                """
                UPDATE workers_meta_state SET
                    enabled = ?,
                    status = CASE
                        WHEN ? = 0 THEN 'DISABLED'
                        WHEN status = 'DISABLED' THEN 'STANDBY'
                        ELSE status
                    END
                WHERE id = ?
                """,
                (1 if enabled else 0, 1 if enabled else 0, worker_id)
            )
            conn.commit()
            return result.rowcount > 0

    def get_meta_workers_summary(self) -> Dict[str, Any]:
        """Retourne un résumé de l'état des workers-meta."""
        workers = self.get_all_meta_workers()
        config = self.get_config()

        scanning = [w for w in workers if w.status == WorkerMetaStatus.SCANNING]
        standby = [w for w in workers if w.status == WorkerMetaStatus.STANDBY]

        return {
            "global_pause": config.global_pause,
            "workers": [
                {
                    "id": w.id,
                    "enabled": w.enabled,
                    "status": w.status.value,
                    "paused": w.paused,
                    "current_task_id": w.current_task_id,
                    "current_folder": w.current_folder,
                    "tasks_scanned": w.tasks_scanned,
                    "files_found": w.files_found,
                    "scan_errors": w.scan_errors,
                    "last_heartbeat": w.last_heartbeat,
                }
                for w in workers
            ],
            "counts": {
                "scanning": len(scanning),
                "standby": len(standby),
            },
        }

    # =========================================================================
    # HELPERS
    # =========================================================================

    def should_process(self) -> bool:
        """Vérifie si le traitement est autorisé (pas de pause globale)."""
        config = self.get_config()
        return not config.global_pause

    def get_available_worker(self) -> Optional[Worker]:
        """Retourne un worker disponible (enabled, not paused, standby)."""
        workers = self.get_enabled_workers()
        for w in workers:
            if not w.paused and w.status == WorkerStatus.STANDBY:
                return w
        return None

    def get_task_remaining_duration(self, task_id: int, exclude_current: bool = True) -> float:
        """
        Retourne la durée totale des fichiers en attente pour une tâche (en secondes).

        v4.0.1: Utilisé pour calculer l'ETA global de la tâche.

        Args:
            task_id: ID de la tâche
            exclude_current: Si True, exclut le premier fichier (celui en cours de traitement)
                            car file_queue.status n'est pas mis à jour par le worker.

        Note: Le worker traite les fichiers dans l'ordre SJF (durée croissante),
        donc le fichier en cours est le premier dans cet ordre.
        """
        with self._get_conn() as conn:
            if exclude_current:
                # Exclure le premier fichier (en cours de traitement) via subquery
                # Le worker utilise SJF donc le fichier en cours est le plus court PENDING
                row = conn.execute(
                    f"""
                    SELECT COALESCE(SUM(duration_seconds), 0) as total
                    FROM file_queue
                    WHERE task_id = ? AND status = 'PENDING'
                      AND id NOT IN (
                          SELECT id FROM file_queue
                          WHERE task_id = ? AND status = 'PENDING'
                          ORDER BY COALESCE(duration_seconds, {DURATION_UNKNOWN_FALLBACK}) ASC
                          LIMIT 1
                      )
                    """,
                    (task_id, task_id)
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT COALESCE(SUM(duration_seconds), 0) as total
                    FROM file_queue
                    WHERE task_id = ? AND status = 'PENDING'
                    """,
                    (task_id,)
                ).fetchone()
            return float(row["total"]) if row else 0.0

    def get_global_remaining_duration(self) -> float:
        """
        Retourne la durée totale de TOUS les fichiers en attente (en secondes).

        v4.1: Calcule la durée de tous les fichiers PENDING dans la file_queue,
        utilisé pour l'ETA global affiché dans le dashboard.
        Note: seuls les fichiers des tâches actives (QUEUED/PROXYING) sont dans la queue.
        """
        with self._get_conn() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(duration_seconds), 0) as total
                FROM file_queue
                WHERE status = 'PENDING'
                """
            ).fetchone()
            return float(row["total"]) if row else 0.0

    def get_workers_summary(self) -> Dict[str, Any]:
        """Retourne un résumé de l'état des workers."""
        config = self.get_config()
        workers = self.get_all_workers()

        working = [w for w in workers if w.status == WorkerStatus.WORKING]
        standby = [w for w in workers if w.status == WorkerStatus.STANDBY]
        paused = [w for w in workers if w.paused]

        # v4.0.1: Construire la liste avec ETA global calculé
        worker_dicts = []
        for w in workers:
            # Calculer ETA global si worker actif sur une tâche
            task_global_eta = 0
            if w.current_task_id and w.encoding_speed and w.encoding_speed > 0:
                remaining_duration = self.get_task_remaining_duration(w.current_task_id)
                # ETA global = ETA fichier en cours + (durée fichiers restants / vitesse)
                task_global_eta = (w.encoding_eta_seconds or 0) + (remaining_duration / w.encoding_speed)

            worker_dicts.append({
                "id": w.id,
                "enabled": w.enabled,
                "status": w.status.value,
                "paused": w.paused,
                "current_task_id": w.current_task_id,
                "current_file_name": w.current_file_name,
                "encoding_percent": w.encoding_percent,
                "encoding_speed": w.encoding_speed,
                "encoding_eta_seconds": w.encoding_eta_seconds,
                "task_global_eta_seconds": round(task_global_eta),  # v4.0.1
            })

        # v4.1: Calculer l'ETA global pour tous les fichiers en attente
        global_remaining_duration = self.get_global_remaining_duration()
        # Vitesse globale = somme des vitesses des workers actifs
        global_speed = sum(w.encoding_speed or 0 for w in working)
        # ETA global = durée restante / vitesse (si vitesse > 0)
        # + max des ETAs fichiers en cours (car ils finiront en parallèle)
        current_files_eta = max((w.encoding_eta_seconds or 0 for w in working), default=0)
        if global_speed > 0:
            global_eta_seconds = current_files_eta + (global_remaining_duration / global_speed)
        else:
            global_eta_seconds = 0

        return {
            "active_count": config.active_workers_count,
            "global_pause": config.global_pause,
            "workers": worker_dicts,
            "counts": {
                "working": len(working),
                "standby": len(standby),
                "paused": len(paused),
            },
            "queue_pending": self.get_pending_count(),
            "global_speed": round(global_speed, 2),  # v4.1
            "global_eta_seconds": round(global_eta_seconds),  # v4.1
            "global_remaining_duration": round(global_remaining_duration),  # v4.1 debug
        }

    # =========================================================================
    # ROBUSTESSE - Cleanup et Watchdog (v3.3.0)
    # =========================================================================

    def cleanup_orphan_workers(self) -> Dict[str, Any]:
        """
        Reset tous les workers orphelins au démarrage de l'API.

        Un worker est orphelin s'il a current_task_id != NULL mais que
        le container worker n'est plus actif (après restart API).

        Returns:
            Dict avec le nombre de workers et tâches réinitialisés
        """
        results = {
            "proxy_workers_reset": 0,
            "scan_workers_reset": 0,
            "tasks_reset_to_queued": 0,
            "tasks_reset_to_ready": 0,
        }

        with self._get_conn() as conn:
            # 1. Reset proxy workers (workers_state)
            cursor = conn.execute("""
                UPDATE workers_state
                SET status = 'STANDBY',
                    current_task_id = NULL,
                    current_file_id = NULL,
                    current_file_name = NULL,
                    encoding_percent = 0,
                    encoding_speed = 0,
                    encoding_eta_seconds = 0
                WHERE current_task_id IS NOT NULL
            """)
            results["proxy_workers_reset"] = cursor.rowcount

            # 2. Reset scan workers (workers_meta_state)
            cursor = conn.execute("""
                UPDATE workers_meta_state
                SET status = 'STANDBY',
                    current_task_id = NULL,
                    current_folder = NULL,
                    started_at = NULL
                WHERE current_task_id IS NOT NULL
            """)
            results["scan_workers_reset"] = cursor.rowcount

            conn.commit()

        logger.warning(f"🔧 [STARTUP] Cleanup orphan workers: {results}")
        return results

    def check_dead_workers(self, heartbeat_timeout_seconds: int = 120) -> Dict[str, Any]:
        """
        Détecte les workers avec heartbeat expiré (> timeout).

        Appelé périodiquement par l'orchestrateur (watchdog).

        Args:
            heartbeat_timeout_seconds: Timeout en secondes (défaut: 120s = 2 min)

        Returns:
            Dict avec les workers détectés comme morts et les actions prises
        """
        from datetime import datetime, timedelta

        results = {
            "dead_proxy_workers": [],
            "dead_scan_workers": [],
            "tasks_reset": 0,
        }

        now = datetime.utcnow()
        timeout_threshold = now - timedelta(seconds=heartbeat_timeout_seconds)
        threshold_iso = timeout_threshold.isoformat()

        with self._get_conn() as conn:
            # 1. Vérifier proxy workers
            dead_proxy = conn.execute("""
                SELECT id, current_task_id, last_heartbeat
                FROM workers_state
                WHERE current_task_id IS NOT NULL
                  AND last_heartbeat IS NOT NULL
                  AND last_heartbeat < ?
            """, (threshold_iso,)).fetchall()

            for row in dead_proxy:
                worker_id = row["id"]
                task_id = row["current_task_id"]
                results["dead_proxy_workers"].append({
                    "worker_id": worker_id,
                    "task_id": task_id,
                    "last_heartbeat": row["last_heartbeat"]
                })

                # Reset le worker
                conn.execute("""
                    UPDATE workers_state
                    SET status = 'STANDBY',
                        current_task_id = NULL,
                        current_file_id = NULL,
                        current_file_name = NULL,
                        encoding_percent = 0
                    WHERE id = ?
                """, (worker_id,))

                logger.warning(f"⚠️ [WATCHDOG] Dead proxy worker {worker_id} detected, task {task_id} orphaned")

            # 2. Vérifier scan workers
            dead_scan = conn.execute("""
                SELECT id, current_task_id, last_heartbeat
                FROM workers_meta_state
                WHERE current_task_id IS NOT NULL
                  AND last_heartbeat IS NOT NULL
                  AND last_heartbeat < ?
            """, (threshold_iso,)).fetchall()

            for row in dead_scan:
                worker_id = row["id"]
                task_id = row["current_task_id"]
                results["dead_scan_workers"].append({
                    "worker_id": worker_id,
                    "task_id": task_id,
                    "last_heartbeat": row["last_heartbeat"]
                })

                # Reset le worker
                conn.execute("""
                    UPDATE workers_meta_state
                    SET status = 'STANDBY',
                        current_task_id = NULL,
                        current_folder = NULL,
                        started_at = NULL
                    WHERE id = ?
                """, (worker_id,))

                logger.warning(f"⚠️ [WATCHDOG] Dead scan worker {worker_id} detected, task {task_id} orphaned")

            conn.commit()

        # Compter le total
        results["tasks_reset"] = len(results["dead_proxy_workers"]) + len(results["dead_scan_workers"])

        return results

    # =========================================================================
    # CONFIGURATION PRIORITÉS (v4.1)
    # =========================================================================

    def get_priority_config(self) -> Dict[str, Any]:
        """
        Récupère la configuration des priorités.

        Returns:
            Dict avec:
            - disable_guest_proxies: bool
            - priority_operators: List[str]
            - priority_cameras: List[str]
        """
        import json

        with self._get_conn() as conn:
            rows = conn.execute("SELECT key, value FROM priority_config").fetchall()

            config = {}
            for row in rows:
                key = row["key"]
                value = row["value"]
                # Convertir JSON si nécessaire
                if key in ("priority_operators", "priority_cameras"):
                    try:
                        config[key] = json.loads(value) if value else []
                    except json.JSONDecodeError:
                        config[key] = []
                elif key == "disable_guest_proxies":
                    config[key] = value.lower() == "true" if value else False
                else:
                    config[key] = value

            return config

    def update_priority_config(self, **kwargs) -> Dict[str, Any]:
        """
        Met à jour la configuration des priorités.

        Args:
            disable_guest_proxies: bool - Si True, invités à priorité 0
            priority_operators: List[str] - Opérateurs prioritaires (+1)
            priority_cameras: List[str] - Caméras prioritaires (+1)

        Returns:
            Configuration mise à jour
        """
        import json

        valid_keys = {"disable_guest_proxies", "priority_operators", "priority_cameras"}
        updates = {k: v for k, v in kwargs.items() if k in valid_keys}

        if not updates:
            return self.get_priority_config()

        with self._get_conn() as conn:
            for key, value in updates.items():
                # Convertir en string pour stockage
                if key in ("priority_operators", "priority_cameras"):
                    value_str = json.dumps(value) if isinstance(value, list) else "[]"
                elif key == "disable_guest_proxies":
                    value_str = "true" if value else "false"
                else:
                    value_str = str(value)

                conn.execute(
                    "INSERT OR REPLACE INTO priority_config (key, value) VALUES (?, ?)",
                    (key, value_str)
                )

            conn.commit()

        logger.info(f"Priority config updated: {updates}")
        return self.get_priority_config()

    def get_available_operators(self) -> List[str]:
        """
        Récupère la liste des opérateurs disponibles depuis shared/config/operators.json.

        Returns:
            Liste des noms d'opérateurs
        """
        import json
        from pathlib import Path

        # Chercher le fichier de config
        config_paths = [
            Path("/app/config/operators.json"),
            Path("/app/mnt_shared/config/operators.json"),
        ]

        for config_path in config_paths:
            if config_path.exists():
                try:
                    with open(config_path) as f:
                        data = json.load(f)
                        return data.get("operators", [])
                except Exception as e:
                    logger.warning(f"Erreur lecture {config_path}: {e}")

        return []

    def get_available_cameras(self) -> List[str]:
        """
        Récupère la liste des caméras disponibles depuis shared/config/cameras.json.

        Returns:
            Liste des noms de caméras
        """
        import json
        from pathlib import Path

        # Chercher le fichier de config
        config_paths = [
            Path("/app/config/cameras.json"),
            Path("/app/mnt_shared/config/cameras.json"),
        ]

        for config_path in config_paths:
            if config_path.exists():
                try:
                    with open(config_path) as f:
                        data = json.load(f)
                        return data.get("cameras", [])
                except Exception as e:
                    logger.warning(f"Erreur lecture {config_path}: {e}")

        return []
