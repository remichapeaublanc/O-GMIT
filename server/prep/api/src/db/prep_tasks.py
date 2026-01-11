"""
O-GMIT B2 Prep - Tasks Database
===============================
Gestion des tâches importées depuis B1.

Version: 1.0.0
Date: 2025-12-13
"""

import sqlite3
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from .models import (
    Task, TaskStatus, TaskHistory,
    task_from_row
)

logger = logging.getLogger(__name__)


class PrepTasksDB:
    """
    Gestionnaire de la base prep_tasks.db.

    Responsabilités:
    - CRUD sur les tâches
    - Gestion des statuts
    - Historique des changements
    """

    def __init__(self, db_path: str):
        """
        Initialise la connexion à la base.

        Args:
            db_path: Chemin vers prep_tasks.db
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
        schema_path = Path(__file__).parent / "schema" / "prep_tasks.sql"
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema not found: {schema_path}")

        with open(schema_path, "r") as f:
            schema_sql = f.read()

        with self._get_conn() as conn:
            conn.executescript(schema_sql)
            conn.commit()

        # Migration automatique des colonnes manquantes
        self._migrate_schema()

    def _migrate_schema(self):
        """Ajoute les colonnes manquantes pour les mises à jour de schéma."""
        # Liste des colonnes attendues dans la table tasks avec leur définition
        expected_columns = {
            "files_unknown": "INTEGER DEFAULT 0",
            "photos_organized": "INTEGER DEFAULT 0",
            "sounds_organized": "INTEGER DEFAULT 0",
            # v4.1: Système de priorités
            "priority_offset": "INTEGER DEFAULT 0",
            "calculated_priority": "INTEGER DEFAULT 2",
            "is_guest": "INTEGER DEFAULT 0",
        }

        with self._get_conn() as conn:
            # Récupérer les colonnes existantes
            cursor = conn.execute("PRAGMA table_info(tasks)")
            existing_columns = {row["name"] for row in cursor.fetchall()}

            # Ajouter les colonnes manquantes
            for col_name, col_def in expected_columns.items():
                if col_name not in existing_columns:
                    try:
                        conn.execute(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_def}")
                        conn.commit()
                        logger.info(f"[Migration] Colonne '{col_name}' ajoutée à la table tasks")
                    except Exception as e:
                        logger.warning(f"[Migration] Erreur ajout colonne '{col_name}': {e}")

    # =========================================================================
    # SYSTÈME DE PRIORITÉS (v4.1)
    # =========================================================================

    @staticmethod
    def is_guest_operator(operator_name: Optional[str]) -> bool:
        """
        Détecte si un opérateur est un invité (nom-XX avec chiffres).

        Args:
            operator_name: Nom de l'opérateur (ex: "REMI" ou "HERVE-07")

        Returns:
            True si invité (pattern nom-XX), False sinon
        """
        import re
        if not operator_name:
            return False
        # Pattern: nom suivi de tiret et chiffres à la fin
        return bool(re.match(r"^.+-\d+$", operator_name.strip()))

    def calculate_priority(
        self,
        operator_name: Optional[str],
        camera_name: Optional[str],
        priority_config: Dict[str, Any],
        priority_offset: int = 0
    ) -> int:
        """
        Calcule la priorité d'une tâche selon la configuration.

        Règles:
        - Base: 2
        - Invité (nom-XX): -1
        - Si disable_guest_proxies ET invité: -1 supplémentaire (= pause)
        - Opérateur prioritaire: +1
        - Caméra prioritaire: +1
        - Offset manuel: +/-

        Args:
            operator_name: Nom de l'opérateur
            camera_name: Nom de la caméra
            priority_config: Configuration des priorités
            priority_offset: Ajustement manuel

        Returns:
            Priorité finale (0-5)
        """
        BASE_PRIORITY = 2
        priority = BASE_PRIORITY

        is_guest = self.is_guest_operator(operator_name)

        # Niveau 1: Pénalité invité (-1)
        if is_guest:
            priority -= 1

        # Niveau 1b: Désactiver proxies invités (-1 supplémentaire)
        if priority_config.get("disable_guest_proxies", False) and is_guest:
            priority -= 1

        # Niveau 2: Opérateurs prioritaires (+1)
        priority_operators = priority_config.get("priority_operators", [])
        if operator_name and operator_name.upper() in [op.upper() for op in priority_operators]:
            priority += 1

        # Niveau 3: Caméras prioritaires (+1)
        priority_cameras = priority_config.get("priority_cameras", [])
        if camera_name and camera_name.upper() in [cam.upper() for cam in priority_cameras]:
            priority += 1

        # Offset manuel
        priority += priority_offset

        # Clamp 0-5
        return max(0, min(5, priority))

    def recalculate_all_priorities(self, priority_config: Dict[str, Any]) -> int:
        """
        Recalcule les priorités de toutes les tâches en attente.

        Appelé quand la configuration change.

        Args:
            priority_config: Nouvelle configuration des priorités

        Returns:
            Nombre de tâches mises à jour
        """
        with self._get_conn() as conn:
            # Récupérer toutes les tâches non terminées
            rows = conn.execute("""
                SELECT id, operator_name, camera_name, priority_offset, is_guest
                FROM tasks
                WHERE status NOT IN ('DONE', 'DONE_WITH_ERRORS', 'ERROR')
            """).fetchall()

            count = 0
            for row in rows:
                task_id = row["id"]
                operator_name = row["operator_name"]
                camera_name = row["camera_name"]
                priority_offset = row["priority_offset"] or 0

                # Recalculer is_guest au cas où
                is_guest = self.is_guest_operator(operator_name)

                new_priority = self.calculate_priority(
                    operator_name, camera_name, priority_config, priority_offset
                )

                conn.execute("""
                    UPDATE tasks
                    SET calculated_priority = ?,
                        is_guest = ?
                    WHERE id = ?
                """, (new_priority, 1 if is_guest else 0, task_id))
                count += 1

            conn.commit()
            logger.info(f"[Priority] Recalculated {count} tasks")
            return count

    def update_task_priority_offset(self, task_id: int, offset_delta: int, priority_config: Dict[str, Any]) -> Optional[int]:
        """
        Modifie l'offset de priorité d'une tâche (+1 ou -1).

        Args:
            task_id: ID de la tâche
            offset_delta: Modification (+1 ou -1)
            priority_config: Configuration actuelle des priorités

        Returns:
            Nouvelle priorité calculée, ou None si tâche non trouvée
        """
        with self._get_conn() as conn:
            row = conn.execute("""
                SELECT operator_name, camera_name, priority_offset, calculated_priority
                FROM tasks WHERE id = ?
            """, (task_id,)).fetchone()

            if not row:
                return None

            old_offset = row["priority_offset"] or 0
            new_offset = old_offset + offset_delta

            # Calculer nouvelle priorité
            new_priority = self.calculate_priority(
                row["operator_name"],
                row["camera_name"],
                priority_config,
                new_offset
            )

            # Vérifier limites (ne pas changer offset si priorité déjà à la limite)
            if new_priority < 0 or new_priority > 5:
                return row["calculated_priority"]

            conn.execute("""
                UPDATE tasks
                SET priority_offset = ?,
                    calculated_priority = ?
                WHERE id = ?
            """, (new_offset, new_priority, task_id))
            conn.commit()

            logger.info(f"[Priority] Task {task_id}: offset {old_offset} -> {new_offset}, priority -> {new_priority}")
            return new_priority

    # =========================================================================
    # CRUD TÂCHES
    # =========================================================================

    def create_task(
        self,
        b1_job_id: str,
        b1_signature: str,
        project_name: str,
        shoot_date: str,
        source_path: str,
        operator_name: Optional[str] = None,
        camera_name: Optional[str] = None,
        card_label: Optional[str] = None,
        b1_expected_files: int = 0,
        b1_expected_size: int = 0,
        priority_config: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Crée une nouvelle tâche.

        v4.1: Calcule automatiquement la priorité initiale.

        Returns:
            ID de la tâche créée
        """
        # Détecter si invité
        is_guest = self.is_guest_operator(operator_name)

        # Calculer priorité initiale
        if priority_config is None:
            priority_config = {}
        initial_priority = self.calculate_priority(
            operator_name, camera_name, priority_config, 0
        )

        with self._get_conn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO tasks (
                    b1_job_id, b1_signature, project_name, shoot_date,
                    source_path, operator_name, camera_name, card_label,
                    b1_expected_files, b1_expected_size, status,
                    is_guest, calculated_priority, priority_offset
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'READY', ?, ?, 0)
                """,
                (
                    b1_job_id, b1_signature, project_name, shoot_date,
                    source_path, operator_name, camera_name, card_label,
                    b1_expected_files, b1_expected_size,
                    1 if is_guest else 0, initial_priority
                )
            )
            task_id = cursor.lastrowid
            conn.commit()

            # Log dans l'historique
            self._add_history(conn, task_id, None, "READY", "api", f"Tâche importée depuis B1 (priorité: {initial_priority})")
            conn.commit()

            logger.info(f"Task created: {task_id} ({b1_job_id}) priority={initial_priority} guest={is_guest}")
            return task_id

    def get_task(self, task_id: int) -> Optional[Task]:
        """Récupère une tâche par son ID."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return task_from_row(dict(row)) if row else None

    def get_task_by_b1_job_id(self, b1_job_id: str) -> Optional[Task]:
        """Récupère une tâche par son job_id B1."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM tasks WHERE b1_job_id = ?", (b1_job_id,)
            ).fetchone()
            return task_from_row(dict(row)) if row else None

    def get_all_tasks(self, include_archived: bool = False) -> List[Task]:
        """Récupère toutes les tâches."""
        with self._get_conn() as conn:
            # TODO: ajouter support archived quand le champ existe
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC"
            ).fetchall()
            return [task_from_row(dict(row)) for row in rows]

    def get_tasks_by_status(
        self,
        status: TaskStatus,
        limit: Optional[int] = None,
        order_by_priority: bool = False
    ) -> List[Task]:
        """
        Récupère les tâches avec un statut donné.

        Args:
            status: Statut à filtrer
            limit: Nombre maximum de résultats (optionnel)
            order_by_priority: Si True, trie par priorité DESC puis FIFO (v4.1)
                               Utilisé par worker-meta pour respecter les priorités
        """
        with self._get_conn() as conn:
            # v4.1: Tri par priorité pour worker-meta (cohérent avec claim_next_task)
            if order_by_priority:
                order_clause = "ORDER BY COALESCE(calculated_priority, 2) DESC, created_at ASC"
            else:
                order_clause = "ORDER BY created_at ASC"

            if limit:
                rows = conn.execute(
                    f"SELECT * FROM tasks WHERE status = ? {order_clause} LIMIT ?",
                    (status.value, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT * FROM tasks WHERE status = ? {order_clause}",
                    (status.value,)
                ).fetchall()
            return [task_from_row(dict(row)) for row in rows]

    def count_tasks_by_status(self, status: TaskStatus) -> int:
        """Compte les tâches avec un statut donné."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as count FROM tasks WHERE status = ?",
                (status.value,)
            ).fetchone()
            return row["count"] if row else 0

    def task_exists_by_signature(self, b1_signature: str) -> bool:
        """Vérifie si une tâche avec cette signature existe déjà."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM tasks WHERE b1_signature = ? LIMIT 1",
                (b1_signature,)
            ).fetchone()
            return row is not None

    def delete_task(self, task_id: int) -> bool:
        """
        Supprime une tâche et son historique.

        Args:
            task_id: ID de la tâche à supprimer

        Returns:
            True si supprimée, False si non trouvée
        """
        with self._get_conn() as conn:
            # L'historique est supprimé automatiquement via ON DELETE CASCADE
            cursor = conn.execute(
                "DELETE FROM tasks WHERE id = ?",
                (task_id,)
            )
            conn.commit()
            deleted = cursor.rowcount > 0
            if deleted:
                logger.info(f"Task {task_id} deleted")
            return deleted

    # =========================================================================
    # GESTION DES STATUTS
    # =========================================================================

    def update_status(
        self,
        task_id: int,
        new_status: TaskStatus,
        changed_by: str = "api",
        message: Optional[str] = None,
        proxy_error: Optional[str] = None,
        scan_error: Optional[str] = None
    ) -> bool:
        """
        Met à jour le statut d'une tâche.

        Args:
            task_id: ID de la tâche
            new_status: Nouveau statut
            changed_by: Qui effectue le changement ('user', 'worker_1', etc.)
            message: Message optionnel pour l'historique
            proxy_error: Message d'erreur proxy (optionnel)
            scan_error: Message d'erreur scan (optionnel)

        Returns:
            True si mise à jour réussie
        """
        with self._get_conn() as conn:
            # Récupérer l'ancien statut
            row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()

            if not row:
                logger.warning(f"Task not found: {task_id}")
                return False

            old_status = row["status"]

            # Construire la requête de mise à jour
            updates = ["status = ?"]
            params = [new_status.value]

            if proxy_error is not None:
                updates.append("proxy_error = ?")
                params.append(proxy_error)

            if scan_error is not None:
                updates.append("scan_error = ?")
                params.append(scan_error)

            params.append(task_id)

            conn.execute(
                f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?",
                params
            )

            # Historique
            self._add_history(conn, task_id, old_status, new_status.value, changed_by, message)
            conn.commit()

            logger.info(f"Task {task_id}: {old_status} -> {new_status.value}")
            return True

    def pause_task(self, task_id: int, changed_by: str = "user") -> bool:
        """Met une tâche en pause (sauvegarde le statut actuel)."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()

            if not row:
                return False

            current_status = row["status"]

            # Ne pas pauser si déjà en pause ou terminée
            if current_status in ("PAUSED", "DONE", "DONE_WITH_ERRORS", "ERROR"):
                logger.warning(f"Cannot pause task {task_id} in status {current_status}")
                return False

            conn.execute(
                """
                UPDATE tasks
                SET status = 'PAUSED', status_before_pause = ?
                WHERE id = ?
                """,
                (current_status, task_id)
            )

            self._add_history(conn, task_id, current_status, "PAUSED", changed_by, "Mise en pause")
            conn.commit()

            logger.info(f"Task {task_id} paused (was {current_status})")
            return True

    def resume_task(self, task_id: int, changed_by: str = "user") -> bool:
        """Reprend une tâche en pause."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT status, status_before_pause FROM tasks WHERE id = ?",
                (task_id,)
            ).fetchone()

            if not row or row["status"] != "PAUSED":
                return False

            resume_status = row["status_before_pause"] or "READY"

            conn.execute(
                """
                UPDATE tasks
                SET status = ?, status_before_pause = NULL
                WHERE id = ?
                """,
                (resume_status, task_id)
            )

            self._add_history(conn, task_id, "PAUSED", resume_status, changed_by, "Reprise")
            conn.commit()

            logger.info(f"Task {task_id} resumed to {resume_status}")
            return True

    # =========================================================================
    # GESTION SCAN
    # =========================================================================

    def start_scan(self, task_id: int) -> bool:
        """Démarre le scan d'une tâche."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()

            if not row or row["status"] != "READY":
                logger.warning(f"Cannot start scan for task {task_id} (status: {row['status'] if row else 'not found'})")
                return False

            now = datetime.utcnow().isoformat()
            conn.execute(
                """
                UPDATE tasks
                SET status = 'SCANNING', scan_started_at = ?
                WHERE id = ?
                """,
                (now, task_id)
            )

            self._add_history(conn, task_id, "READY", "SCANNING", "api", "Scan démarré")
            conn.commit()
            return True

    def complete_scan(
        self,
        task_id: int,
        files_total: int,
        files_video_master: int,
        files_camera_proxy: int = 0,
        files_audio: int = 0,
        files_photo: int = 0,
        files_symbiote: int = 0,
        files_system: int = 0,
        files_unknown: int = 0,
        error: Optional[str] = None
    ) -> bool:
        """Termine le scan d'une tâche avec les compteurs."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()

            new_status = "ERROR" if error else "SCANNED"

            conn.execute(
                """
                UPDATE tasks SET
                    status = ?,
                    scan_completed_at = ?,
                    scan_error = ?,
                    files_total = ?,
                    files_video_master = ?,
                    files_camera_proxy = ?,
                    files_audio = ?,
                    files_photo = ?,
                    files_symbiote = ?,
                    files_system = ?,
                    files_unknown = ?,
                    proxies_total = ?
                WHERE id = ?
                """,
                (
                    new_status, now, error,
                    files_total, files_video_master, files_camera_proxy,
                    files_audio, files_photo, files_symbiote, files_system,
                    files_unknown,
                    files_video_master,  # proxies_total = nombre de vidéos master
                    task_id
                )
            )

            msg = f"Scan terminé: {files_total} fichiers, {files_video_master} vidéos"
            if error:
                msg = f"Erreur scan: {error}"

            self._add_history(conn, task_id, "SCANNING", new_status, "worker_meta", msg)
            conn.commit()
            return True

    # =========================================================================
    # GESTION PROXY
    # =========================================================================

    def queue_for_proxy(self, task_id: int) -> bool:
        """Met une tâche en queue pour génération proxy."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT status, files_video_master FROM tasks WHERE id = ?",
                (task_id,)
            ).fetchone()

            if not row or row["status"] != "SCANNED":
                logger.warning(f"Cannot queue task {task_id} (status: {row['status'] if row else 'not found'})")
                return False

            if row["files_video_master"] == 0:
                # Pas de vidéos à traiter, passer directement à DONE
                conn.execute(
                    "UPDATE tasks SET status = 'DONE' WHERE id = ?",
                    (task_id,)
                )
                self._add_history(conn, task_id, "SCANNED", "DONE", "api", "Aucune vidéo à traiter")
            else:
                conn.execute(
                    "UPDATE tasks SET status = 'QUEUED' WHERE id = ?",
                    (task_id,)
                )
                self._add_history(conn, task_id, "SCANNED", "QUEUED", "api", "En queue proxy")

            conn.commit()
            return True

    def assign_to_worker(self, task_id: int, worker_id: int) -> bool:
        """Assigne une tâche à un worker."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()

            result = conn.execute(
                """
                UPDATE tasks
                SET status = 'PROXYING', assigned_worker_id = ?, assigned_at = ?,
                    proxy_started_at = COALESCE(proxy_started_at, ?)
                WHERE id = ? AND status = 'QUEUED'
                """,
                (worker_id, now, now, task_id)
            )

            if result.rowcount == 0:
                return False

            self._add_history(conn, task_id, "QUEUED", "PROXYING", f"worker_{worker_id}", "Assignée au worker")
            conn.commit()

            logger.info(f"Task {task_id} assigned to worker {worker_id}")
            return True

    def set_dominant_pipeline(self, task_id: int, pipeline_type: str) -> bool:
        """
        v4.0: Définit le type de pipeline dominant d'une tâche.

        Args:
            task_id: ID de la tâche
            pipeline_type: 'GPU' ou 'HYBRID'

        Returns:
            True si mise à jour réussie
        """
        with self._get_conn() as conn:
            result = conn.execute(
                "UPDATE tasks SET dominant_pipeline_type = ? WHERE id = ?",
                (pipeline_type, task_id)
            )
            conn.commit()
            return result.rowcount > 0

    def release_from_worker(self, task_id: int, worker_id: int) -> bool:
        """Libère une tâche d'un worker (retour en queue)."""
        with self._get_conn() as conn:
            result = conn.execute(
                """
                UPDATE tasks
                SET status = 'QUEUED', assigned_worker_id = NULL
                WHERE id = ? AND assigned_worker_id = ?
                """,
                (task_id, worker_id)
            )

            if result.rowcount > 0:
                self._add_history(conn, task_id, "PROXYING", "QUEUED", f"worker_{worker_id}", "Libérée du worker")
                conn.commit()
                return True
            return False

    def clear_assignment(self, task_id: int) -> bool:
        """
        Nettoie l'assignation worker d'une tâche.

        Utilisé quand une tâche passe en ERROR ou est re-mise en queue après erreur.
        Cela permet au claim_next_task de retrouver cette tâche.

        Returns:
            True si mise à jour réussie
        """
        with self._get_conn() as conn:
            result = conn.execute(
                "UPDATE tasks SET assigned_worker_id = NULL, assigned_at = NULL WHERE id = ?",
                (task_id,)
            )
            conn.commit()
            return result.rowcount > 0

    def set_scan_error(self, task_id: int, error: str) -> bool:
        """
        Enregistre une erreur de scan sur une tâche.

        Args:
            task_id: ID de la tâche
            error: Message d'erreur

        Returns:
            True si mise à jour réussie
        """
        with self._get_conn() as conn:
            result = conn.execute(
                "UPDATE tasks SET scan_error = ? WHERE id = ?",
                (error, task_id)
            )
            conn.commit()
            return result.rowcount > 0

    def update_proxy_progress(
        self,
        task_id: int,
        proxies_completed: int,
        proxies_failed: int = 0,
        proxies_skipped: int = 0
    ):
        """Met à jour la progression des proxies."""
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE tasks SET
                    proxies_completed = ?,
                    proxies_failed = ?,
                    proxies_skipped = ?
                WHERE id = ?
                """,
                (proxies_completed, proxies_failed, proxies_skipped, task_id)
            )
            conn.commit()

    def update_organization_progress(
        self,
        task_id: int,
        photos_organized: int = 0,
        sounds_organized: int = 0
    ):
        """Met à jour la progression de l'organisation photos/sons."""
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE tasks SET
                    photos_organized = ?,
                    sounds_organized = ?
                WHERE id = ?
                """,
                (photos_organized, sounds_organized, task_id)
            )
            conn.commit()

    def recalculate_proxy_counts(self, task_id: int) -> Dict[str, int]:
        """
        v4.1: Recalcule les compteurs de proxies depuis file_queue.

        Utilisé après cleanup des doublons FAILED pour remettre les compteurs à jour.
        Compte uniquement le status le plus récent par file_id.

        Returns:
            Dict avec completed, failed, skipped
        """
        # Utiliser la connexion prep_queues pour accéder à file_queue
        import sqlite3
        # self.db_path est un Path, convertir en string pour le replace
        queues_db_path = str(self.db_path).replace("prep_tasks.db", "prep_queues.db")

        with sqlite3.connect(queues_db_path) as queues_conn:
            queues_conn.row_factory = sqlite3.Row

            # Compter les fichiers uniques par status (prendre le plus récent par file_id)
            row = queues_conn.execute("""
                WITH latest_status AS (
                    SELECT file_id, status
                    FROM file_queue
                    WHERE task_id = ?
                    AND id IN (
                        SELECT MAX(id) FROM file_queue
                        WHERE task_id = ?
                        GROUP BY file_id
                    )
                )
                SELECT
                    COUNT(CASE WHEN status = 'DONE' THEN 1 END) as completed,
                    COUNT(CASE WHEN status = 'FAILED' THEN 1 END) as failed,
                    COUNT(CASE WHEN status = 'SKIPPED' THEN 1 END) as skipped
                FROM latest_status
            """, (task_id, task_id)).fetchone()

            counts = {
                "completed": row["completed"] or 0,
                "failed": row["failed"] or 0,
                "skipped": row["skipped"] or 0
            }

        # Mettre à jour les compteurs dans tasks
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE tasks SET
                    proxies_completed = ?,
                    proxies_failed = ?,
                    proxies_skipped = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (counts["completed"], counts["failed"], counts["skipped"],
                 datetime.utcnow().isoformat(), task_id)
            )
            conn.commit()
            logger.info(
                f"[Task {task_id}] Proxy counts recalculated: "
                f"completed={counts['completed']}, failed={counts['failed']}, skipped={counts['skipped']}"
            )

        return counts

    def update_source_path(self, task_id: int, new_path: str):
        """
        Met à jour le chemin source d'une tâche.

        Utilisé quand B1 renomme/déplace un job (JOB_PATH_CHANGED).
        """
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE tasks SET
                    source_path = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (new_path, datetime.utcnow().isoformat(), task_id)
            )
            conn.commit()

    def complete_proxy(self, task_id: int, error: Optional[str] = None) -> bool:
        """Termine la génération proxy d'une tâche."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT proxies_total, proxies_completed, proxies_failed FROM tasks WHERE id = ?",
                (task_id,)
            ).fetchone()

            if not row:
                return False

            now = datetime.utcnow().isoformat()

            # Déterminer le statut final
            if error:
                new_status = "ERROR"
            elif row["proxies_failed"] > 0:
                new_status = "DONE_WITH_ERRORS"
            else:
                new_status = "DONE"

            conn.execute(
                """
                UPDATE tasks SET
                    status = ?,
                    proxy_completed_at = ?,
                    proxy_error = ?,
                    assigned_worker_id = NULL
                WHERE id = ?
                """,
                (new_status, now, error, task_id)
            )

            msg = f"Proxy terminé: {row['proxies_completed']}/{row['proxies_total']}"
            if error:
                msg = f"Erreur proxy: {error}"

            self._add_history(conn, task_id, "PROXYING", new_status, "api", msg)
            conn.commit()

            logger.info(f"Task {task_id} proxy completed: {new_status}")
            return True

    # =========================================================================
    # CLAIM ATOMIQUE
    # =========================================================================

    def claim_next_task(self, worker_id: int, preferred_pipeline: str = "ANY") -> Optional[Task]:
        """
        Réclame atomiquement la prochaine tâche disponible pour un worker.

        v4.0: Filtre par type de pipeline selon la spécialisation du worker.
        v4.1: Tri par priorité (plus haute d'abord), puis FIFO.
              Exclut les tâches avec calculated_priority = 0 (en pause).

        Args:
            worker_id: ID du worker
            preferred_pipeline: 'GPU', 'HYBRID' ou 'ANY'
                - GPU: uniquement tâches GPU (hevc, h264 8-bit)
                - HYBRID: uniquement tâches HYBRID (h264 10-bit/422, prores, dnxhd)
                - ANY: toutes les tâches (fallback)

        Returns:
            La tâche assignée, ou None si aucune disponible
        """
        with self._get_conn() as conn:
            # Transaction avec IMMEDIATE pour éviter les race conditions
            conn.execute("BEGIN IMMEDIATE")

            try:
                # v4.0: Filtre par pipeline selon la spécialisation du worker
                # v4.1: Tri par priorité DESC puis FIFO, exclut priorité 0
                if preferred_pipeline in ("GPU", "HYBRID"):
                    # Worker spécialisé: uniquement tâches du bon type
                    row = conn.execute(
                        """
                        SELECT id FROM tasks
                        WHERE status = 'QUEUED'
                          AND assigned_worker_id IS NULL
                          AND dominant_pipeline_type = ?
                          AND COALESCE(calculated_priority, 2) > 0
                        ORDER BY COALESCE(calculated_priority, 2) DESC, created_at ASC
                        LIMIT 1
                        """,
                        (preferred_pipeline,)
                    ).fetchone()
                else:
                    # Worker ANY: prend n'importe quelle tâche
                    row = conn.execute(
                        """
                        SELECT id FROM tasks
                        WHERE status = 'QUEUED'
                          AND assigned_worker_id IS NULL
                          AND COALESCE(calculated_priority, 2) > 0
                        ORDER BY COALESCE(calculated_priority, 2) DESC, created_at ASC
                        LIMIT 1
                        """
                    ).fetchone()

                if not row:
                    conn.rollback()
                    return None

                task_id = row["id"]
                now = datetime.utcnow().isoformat()

                # Assigner au worker
                conn.execute(
                    """
                    UPDATE tasks SET
                        status = 'PROXYING',
                        assigned_worker_id = ?,
                        assigned_at = ?,
                        proxy_started_at = COALESCE(proxy_started_at, ?)
                    WHERE id = ?
                    """,
                    (worker_id, now, now, task_id)
                )

                # Historique
                self._add_history(conn, task_id, "QUEUED", "PROXYING", f"worker_{worker_id}", "Claim atomique")

                conn.commit()

                # Récupérer la tâche complète
                return self.get_task(task_id)

            except Exception as e:
                conn.rollback()
                logger.error(f"Claim failed for worker {worker_id}: {e}")
                raise

    # =========================================================================
    # HISTORIQUE
    # =========================================================================

    def _add_history(
        self,
        conn: sqlite3.Connection,
        task_id: int,
        old_status: Optional[str],
        new_status: str,
        changed_by: str,
        message: Optional[str] = None
    ):
        """Ajoute une entrée dans l'historique (dans une transaction existante)."""
        conn.execute(
            """
            INSERT INTO task_history (task_id, old_status, new_status, changed_by, message)
            VALUES (?, ?, ?, ?, ?)
            """,
            (task_id, old_status, new_status, changed_by, message)
        )

    def get_task_history(self, task_id: int) -> List[TaskHistory]:
        """Récupère l'historique d'une tâche."""
        with self._get_conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM task_history
                WHERE task_id = ?
                ORDER BY created_at DESC
                """,
                (task_id,)
            ).fetchall()

            return [
                TaskHistory(
                    id=row["id"],
                    task_id=row["task_id"],
                    old_status=row["old_status"],
                    new_status=row["new_status"],
                    changed_by=row["changed_by"],
                    message=row["message"],
                    created_at=row["created_at"]
                )
                for row in rows
            ]

    # =========================================================================
    # STATISTIQUES
    # =========================================================================

    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques des tâches."""
        with self._get_conn() as conn:
            # Comptage par statut
            rows = conn.execute(
                """
                SELECT status, COUNT(*) as count
                FROM tasks
                GROUP BY status
                """
            ).fetchall()

            by_status = {row["status"]: row["count"] for row in rows}

            # Totaux
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) as total,
                    SUM(files_total) as files_total,
                    SUM(files_video_master) as videos_total,
                    SUM(proxies_completed) as proxies_completed,
                    SUM(proxies_failed) as proxies_failed
                FROM tasks
                """
            ).fetchone()

            # Stats par catégorie (pour sidebar)
            # Pending = READY, SYNCED, SCANNED (prêtes mais pas en cours)
            pending_stats = conn.execute(
                """
                SELECT
                    COUNT(*) as tasks,
                    COALESCE(SUM(files_total), 0) as files,
                    COALESCE(SUM(files_video_master), 0) as rushes,
                    COALESCE(SUM(proxies_completed), 0) as proxies
                FROM tasks
                WHERE status IN ('READY', 'SYNCED', 'SCANNED')
                """
            ).fetchone()

            # Running = SCANNING, QUEUED, PROXYING
            running_stats = conn.execute(
                """
                SELECT
                    COUNT(*) as tasks,
                    COALESCE(SUM(files_total), 0) as files,
                    COALESCE(SUM(files_video_master), 0) as rushes,
                    COALESCE(SUM(proxies_completed), 0) as proxies
                FROM tasks
                WHERE status IN ('SCANNING', 'QUEUED', 'PROXYING')
                """
            ).fetchone()

            # Completed = DONE (sans erreurs)
            completed_stats = conn.execute(
                """
                SELECT
                    COUNT(*) as tasks,
                    COALESCE(SUM(files_total), 0) as files,
                    COALESCE(SUM(files_video_master), 0) as rushes,
                    COALESCE(SUM(proxies_completed), 0) as proxies
                FROM tasks
                WHERE status = 'DONE'
                """
            ).fetchone()

            return {
                "by_status": by_status,
                "total_tasks": totals["total"] or 0,
                "total_files": totals["files_total"] or 0,
                "total_videos": totals["videos_total"] or 0,
                "proxies_completed": totals["proxies_completed"] or 0,
                "proxies_failed": totals["proxies_failed"] or 0,
                # Stats par catégorie
                "by_category": {
                    "pending": {
                        "tasks": pending_stats["tasks"] or 0,
                        "files": pending_stats["files"] or 0,
                        "rushes": pending_stats["rushes"] or 0,
                        "proxies": pending_stats["proxies"] or 0,
                    },
                    "running": {
                        "tasks": running_stats["tasks"] or 0,
                        "files": running_stats["files"] or 0,
                        "rushes": running_stats["rushes"] or 0,
                        "proxies": running_stats["proxies"] or 0,
                    },
                    "completed": {
                        "tasks": completed_stats["tasks"] or 0,
                        "files": completed_stats["files"] or 0,
                        "rushes": completed_stats["rushes"] or 0,
                        "proxies": completed_stats["proxies"] or 0,
                    },
                },
            }

    def get_files_awaiting_proxy(self) -> int:
        """
        Calcule le nombre de fichiers en attente de proxy.

        = Sum(files_video_master) des tâches éligibles au proxy
          - Sum(proxies_completed) de ces mêmes tâches

        Tâches éligibles: SCANNED, QUEUED, PROXYING
        """
        with self._get_conn() as conn:
            row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(files_video_master), 0) as total_masters,
                    COALESCE(SUM(proxies_completed), 0) as completed
                FROM tasks
                WHERE status IN ('SCANNED', 'QUEUED', 'PROXYING')
                """
            ).fetchone()

            total_masters = row["total_masters"] or 0
            completed = row["completed"] or 0

            return max(0, total_masters - completed)

    # =========================================================================
    # CLEANUP ORPHAN TASKS (v3.3.0)
    # =========================================================================

    def cleanup_orphan_tasks(self) -> Dict[str, Any]:
        """
        Reset les tâches orphelines au démarrage de l'API.

        Une tâche est orpheline si:
        - PROXYING sans worker actif → reset QUEUED
        - SCANNING sans scanner actif → reset READY

        Appelé après cleanup_orphan_workers() au startup.

        Returns:
            Dict avec le nombre de tâches réinitialisées
        """
        results = {
            "proxying_to_queued": 0,
            "scanning_to_ready": 0,
        }

        with self._get_conn() as conn:
            # 1. Reset PROXYING → QUEUED
            cursor = conn.execute("""
                UPDATE tasks
                SET status = 'QUEUED',
                    assigned_worker_id = NULL,
                    assigned_at = NULL
                WHERE status = 'PROXYING'
            """)
            results["proxying_to_queued"] = cursor.rowcount

            # Ajouter historique pour chaque tâche reset
            if results["proxying_to_queued"] > 0:
                now = datetime.utcnow().isoformat()
                for row in conn.execute("SELECT id FROM tasks WHERE status = 'QUEUED' AND assigned_at IS NULL AND proxy_started_at IS NOT NULL").fetchall():
                    self._add_history(conn, row["id"], "PROXYING", "QUEUED", "api_startup", "Reset orphan task")

            # 2. Reset SCANNING → READY
            cursor = conn.execute("""
                UPDATE tasks
                SET status = 'READY'
                WHERE status = 'SCANNING'
            """)
            results["scanning_to_ready"] = cursor.rowcount

            conn.commit()

        if results["proxying_to_queued"] > 0 or results["scanning_to_ready"] > 0:
            logger.warning(f"🔧 [STARTUP] Cleanup orphan tasks: {results}")

        return results
