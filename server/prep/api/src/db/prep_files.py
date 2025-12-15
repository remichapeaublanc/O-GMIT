"""
O-GMIT B2 Prep - Files Database
===============================
Gestion des fichiers découverts et des proxies générés.

Version: 1.0.0
Date: 2025-12-13
"""

import sqlite3
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from .models import (
    File, Proxy, FileClassification, ProxyStatus, SymbioteType,
    file_from_row, proxy_from_row
)

logger = logging.getLogger(__name__)


class PrepFilesDB:
    """
    Gestionnaire de la base prep_files.db.

    Responsabilités:
    - Index des fichiers découverts lors du scan
    - Métadonnées techniques (ffprobe)
    - Gestion des proxies générés
    - Cache de déduplication
    - Fichiers symbiotes
    """

    def __init__(self, db_path: str):
        """
        Initialise la connexion à la base.

        Args:
            db_path: Chemin vers prep_files.db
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
        schema_path = Path(__file__).parent / "schema" / "prep_files.sql"
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema not found: {schema_path}")

        with open(schema_path, "r") as f:
            schema_sql = f.read()

        with self._get_conn() as conn:
            conn.executescript(schema_sql)
            conn.commit()

    # =========================================================================
    # FICHIERS
    # =========================================================================

    def add_file(
        self,
        task_id: int,
        filename: str,
        relative_path: str,
        absolute_path: str,
        file_size: int,
        classification: FileClassification,
        classification_reason: Optional[str] = None,
        file_hash: Optional[str] = None,
        mime_type: Optional[str] = None,
    ) -> int:
        """
        Ajoute un fichier découvert.

        Returns:
            ID du fichier créé
        """
        with self._get_conn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO files (
                    task_id, filename, relative_path, absolute_path,
                    file_size, classification, classification_reason,
                    file_hash, mime_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id, relative_path) DO UPDATE SET
                    file_size = excluded.file_size,
                    classification = excluded.classification,
                    classification_reason = excluded.classification_reason,
                    file_hash = excluded.file_hash
                """,
                (
                    task_id, filename, relative_path, absolute_path,
                    file_size, classification.value, classification_reason,
                    file_hash, mime_type
                )
            )
            conn.commit()
            return cursor.lastrowid

    def get_file(self, file_id: int) -> Optional[File]:
        """Récupère un fichier par son ID."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM files WHERE id = ?", (file_id,)
            ).fetchone()
            return file_from_row(dict(row)) if row else None

    def get_files_by_task(
        self,
        task_id: int,
        classification: Optional[FileClassification] = None
    ) -> List[File]:
        """Récupère les fichiers d'une tâche."""
        with self._get_conn() as conn:
            if classification:
                rows = conn.execute(
                    """
                    SELECT * FROM files
                    WHERE task_id = ? AND classification = ?
                    ORDER BY relative_path
                    """,
                    (task_id, classification.value)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM files WHERE task_id = ? ORDER BY relative_path",
                    (task_id,)
                ).fetchall()
            return [file_from_row(dict(row)) for row in rows]

    def get_video_masters(self, task_id: int) -> List[File]:
        """Récupère les vidéos master (à transcoder) d'une tâche."""
        return self.get_files_by_task(task_id, FileClassification.VIDEO_MASTER)

    def update_file_metadata(
        self,
        file_id: int,
        duration_ms: Optional[int] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        framerate: Optional[str] = None,
        codec_name: Optional[str] = None,
        codec_profile: Optional[str] = None,
        pixel_format: Optional[str] = None,
        bit_depth: Optional[int] = None,
        color_space: Optional[str] = None,
        color_transfer: Optional[str] = None,
        bitrate: Optional[int] = None,
        audio_codec: Optional[str] = None,
        audio_channels: Optional[int] = None,
        audio_sample_rate: Optional[int] = None,
    ):
        """Met à jour les métadonnées d'un fichier (ffprobe)."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            conn.execute(
                """
                UPDATE files SET
                    duration_ms = COALESCE(?, duration_ms),
                    width = COALESCE(?, width),
                    height = COALESCE(?, height),
                    framerate = COALESCE(?, framerate),
                    codec_name = COALESCE(?, codec_name),
                    codec_profile = COALESCE(?, codec_profile),
                    pixel_format = COALESCE(?, pixel_format),
                    bit_depth = COALESCE(?, bit_depth),
                    color_space = COALESCE(?, color_space),
                    color_transfer = COALESCE(?, color_transfer),
                    bitrate = COALESCE(?, bitrate),
                    audio_codec = COALESCE(?, audio_codec),
                    audio_channels = COALESCE(?, audio_channels),
                    audio_sample_rate = COALESCE(?, audio_sample_rate),
                    analyzed_at = ?
                WHERE id = ?
                """,
                (
                    duration_ms, width, height, framerate, codec_name,
                    codec_profile, pixel_format, bit_depth, color_space,
                    color_transfer, bitrate, audio_codec, audio_channels,
                    audio_sample_rate, now, file_id
                )
            )
            conn.commit()

    def update_file_classification(
        self,
        file_id: int,
        classification: FileClassification,
        reason: Optional[str] = None
    ):
        """Met à jour la classification d'un fichier."""
        with self._get_conn() as conn:
            conn.execute(
                """
                UPDATE files SET classification = ?, classification_reason = ?
                WHERE id = ?
                """,
                (classification.value, reason, file_id)
            )
            conn.commit()

    def set_file_hash(self, file_id: int, file_hash: str):
        """Définit le hash d'un fichier."""
        with self._get_conn() as conn:
            conn.execute(
                "UPDATE files SET file_hash = ? WHERE id = ?",
                (file_hash, file_id)
            )
            conn.commit()

    def get_file_counts_by_task(self, task_id: int) -> Dict[str, int]:
        """Retourne les compteurs par classification pour une tâche."""
        with self._get_conn() as conn:
            rows = conn.execute(
                """
                SELECT classification, COUNT(*) as count
                FROM files
                WHERE task_id = ?
                GROUP BY classification
                """,
                (task_id,)
            ).fetchall()

            counts = {row["classification"]: row["count"] for row in rows}
            return counts

    def delete_files_by_task(self, task_id: int):
        """Supprime tous les fichiers d'une tâche."""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM files WHERE task_id = ?", (task_id,))
            conn.commit()

    # =========================================================================
    # PROXIES
    # =========================================================================

    def create_proxy(
        self,
        file_id: int,
        task_id: int,
        proxy_filename: str,
        proxy_path: str,
        ffmpeg_profile_id: str,
        source_hash: Optional[str] = None
    ) -> int:
        """
        Crée une entrée proxy.

        Returns:
            ID du proxy créé
        """
        with self._get_conn() as conn:
            cursor = conn.execute(
                """
                INSERT INTO proxies (
                    file_id, task_id, proxy_filename, proxy_path,
                    ffmpeg_profile_id, source_hash, status
                ) VALUES (?, ?, ?, ?, ?, ?, 'PENDING')
                """,
                (file_id, task_id, proxy_filename, proxy_path, ffmpeg_profile_id, source_hash)
            )
            conn.commit()
            return cursor.lastrowid

    def get_proxy(self, proxy_id: int) -> Optional[Proxy]:
        """Récupère un proxy par son ID."""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM proxies WHERE id = ?", (proxy_id,)
            ).fetchone()
            return proxy_from_row(dict(row)) if row else None

    def get_proxy_by_file(self, file_id: int, profile_id: str) -> Optional[Proxy]:
        """Récupère le proxy d'un fichier pour un profil donné."""
        with self._get_conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM proxies
                WHERE file_id = ? AND ffmpeg_profile_id = ?
                """,
                (file_id, profile_id)
            ).fetchone()
            return proxy_from_row(dict(row)) if row else None

    def get_proxies_by_task(self, task_id: int) -> List[Proxy]:
        """Récupère tous les proxies d'une tâche."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM proxies WHERE task_id = ? ORDER BY id",
                (task_id,)
            ).fetchall()
            return [proxy_from_row(dict(row)) for row in rows]

    def start_proxy_generation(self, proxy_id: int, worker_id: int):
        """Marque le début de la génération d'un proxy."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            conn.execute(
                """
                UPDATE proxies SET
                    status = 'GENERATING',
                    generation_started_at = ?,
                    worker_id = ?
                WHERE id = ?
                """,
                (now, worker_id, proxy_id)
            )
            conn.commit()

    def complete_proxy_generation(
        self,
        proxy_id: int,
        success: bool,
        proxy_size: Optional[int] = None,
        duration_ms: Optional[int] = None,
        speed: Optional[float] = None,
        proxy_hash: Optional[str] = None,
        error_message: Optional[str] = None
    ):
        """Marque la fin de la génération d'un proxy."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            status = ProxyStatus.DONE.value if success else ProxyStatus.FAILED.value

            conn.execute(
                """
                UPDATE proxies SET
                    status = ?,
                    proxy_size = ?,
                    generation_completed_at = ?,
                    generation_duration_ms = ?,
                    generation_speed = ?,
                    proxy_hash = ?,
                    error_message = ?
                WHERE id = ?
                """,
                (
                    status, proxy_size, now, duration_ms, speed,
                    proxy_hash, error_message, proxy_id
                )
            )
            conn.commit()

    def skip_proxy(
        self,
        proxy_id: int,
        reason: str,
        deduplicated_from_id: Optional[int] = None
    ):
        """Marque un proxy comme ignoré (dédupliqué, etc.)."""
        with self._get_conn() as conn:
            now = datetime.utcnow().isoformat()
            conn.execute(
                """
                UPDATE proxies SET
                    status = 'SKIPPED',
                    generation_completed_at = ?,
                    error_message = ?,
                    deduplicated_from_id = ?
                WHERE id = ?
                """,
                (now, reason, deduplicated_from_id, proxy_id)
            )
            conn.commit()

    def get_proxy_stats(self, task_id: Optional[int] = None) -> Dict[str, int]:
        """Retourne les stats de proxies."""
        with self._get_conn() as conn:
            if task_id:
                rows = conn.execute(
                    """
                    SELECT status, COUNT(*) as count
                    FROM proxies
                    WHERE task_id = ?
                    GROUP BY status
                    """,
                    (task_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT status, COUNT(*) as count
                    FROM proxies
                    GROUP BY status
                    """
                ).fetchall()

            return {row["status"]: row["count"] for row in rows}

    # =========================================================================
    # DÉDUPLICATION
    # =========================================================================

    def check_deduplication(self, source_hash: str) -> Optional[Dict]:
        """
        Vérifie si un proxy existe déjà pour ce hash source.

        Returns:
            Dict avec proxy_id et proxy_path si trouvé, None sinon
        """
        with self._get_conn() as conn:
            row = conn.execute(
                """
                SELECT id, proxy_path FROM deduplication_cache
                WHERE source_hash = ?
                """,
                (source_hash,)
            ).fetchone()

            if row:
                # Mettre à jour le compteur d'utilisation
                conn.execute(
                    """
                    UPDATE deduplication_cache SET
                        last_used_at = datetime('now'),
                        use_count = use_count + 1
                    WHERE source_hash = ?
                    """,
                    (source_hash,)
                )
                conn.commit()
                return {"proxy_id": row["id"], "proxy_path": row["proxy_path"]}

            return None

    def add_to_dedup_cache(
        self,
        source_hash: str,
        proxy_id: int,
        proxy_path: str,
        source_size: int,
        source_duration_ms: Optional[int] = None
    ):
        """Ajoute une entrée au cache de déduplication."""
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO deduplication_cache (
                    source_hash, proxy_id, proxy_path, source_size, source_duration_ms
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (source_hash, proxy_id, proxy_path, source_size, source_duration_ms)
            )
            conn.commit()

    # =========================================================================
    # SYMBIOTES
    # =========================================================================

    def link_symbiote(
        self,
        file_id: int,
        parent_video_id: Optional[int],
        symbiote_type: SymbioteType
    ):
        """Lie un fichier symbiote à sa vidéo parente."""
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO symbiotes (file_id, parent_video_id, symbiote_type)
                VALUES (?, ?, ?)
                """,
                (file_id, parent_video_id, symbiote_type.value)
            )
            conn.commit()

    def get_symbiotes_for_video(self, video_file_id: int) -> List[File]:
        """Récupère les symbiotes associés à une vidéo."""
        with self._get_conn() as conn:
            rows = conn.execute(
                """
                SELECT f.* FROM files f
                JOIN symbiotes s ON s.file_id = f.id
                WHERE s.parent_video_id = ?
                """,
                (video_file_id,)
            ).fetchall()
            return [file_from_row(dict(row)) for row in rows]

    # =========================================================================
    # STATISTIQUES
    # =========================================================================

    def get_task_summary(self, task_id: int) -> Dict[str, Any]:
        """Retourne un résumé complet des fichiers et proxies d'une tâche."""
        file_counts = self.get_file_counts_by_task(task_id)
        proxy_stats = self.get_proxy_stats(task_id)

        with self._get_conn() as conn:
            # Taille totale des fichiers
            row = conn.execute(
                "SELECT SUM(file_size) as total FROM files WHERE task_id = ?",
                (task_id,)
            ).fetchone()
            total_size = row["total"] or 0

            # Taille des proxies générés
            row = conn.execute(
                "SELECT SUM(proxy_size) as total FROM proxies WHERE task_id = ? AND status = 'DONE'",
                (task_id,)
            ).fetchone()
            proxy_size = row["total"] or 0

            # Durée totale des vidéos
            row = conn.execute(
                """
                SELECT SUM(duration_ms) as total FROM files
                WHERE task_id = ? AND classification = 'VIDEO_MASTER'
                """,
                (task_id,)
            ).fetchone()
            total_duration = row["total"] or 0

        return {
            "file_counts": file_counts,
            "proxy_stats": proxy_stats,
            "total_size_bytes": total_size,
            "proxy_size_bytes": proxy_size,
            "compression_ratio": (proxy_size / total_size * 100) if total_size > 0 else 0,
            "total_duration_ms": total_duration,
        }

    def get_global_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques globales des fichiers."""
        with self._get_conn() as conn:
            # Fichiers par classification
            file_rows = conn.execute(
                """
                SELECT classification, COUNT(*) as count, SUM(file_size) as size
                FROM files GROUP BY classification
                """
            ).fetchall()

            # Proxies par statut
            proxy_rows = conn.execute(
                """
                SELECT status, COUNT(*) as count, SUM(proxy_size) as size
                FROM proxies GROUP BY status
                """
            ).fetchall()

            # Dedup cache stats
            dedup_row = conn.execute(
                "SELECT COUNT(*) as count, SUM(use_count) as uses FROM deduplication_cache"
            ).fetchone()

        return {
            "files": {
                row["classification"]: {
                    "count": row["count"],
                    "size_bytes": row["size"] or 0
                }
                for row in file_rows
            },
            "proxies": {
                row["status"]: {
                    "count": row["count"],
                    "size_bytes": row["size"] or 0
                }
                for row in proxy_rows
            },
            "deduplication": {
                "cached_entries": dedup_row["count"] or 0,
                "total_uses": dedup_row["uses"] or 0,
            }
        }
