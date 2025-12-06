"""
O-GMIT Brique 4 - Index des Médias
===================================
SQLite database pour indexer les clips et leurs métadonnées.
"""

import sqlite3
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict
import json

from xml_generator import get_media_info


class MediaIndex:
    """
    Index SQLite des médias pour recherche et organisation.

    Tables:
    - clips: Informations sur chaque clip
    - metadata: Métadonnées additionnelles (key-value)
    - exports: Historique des exports XML
    """

    def __init__(self, db_path: str = "media_index.db"):
        """
        Initialise l'index.

        Args:
            db_path: Chemin de la base de données SQLite
        """
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Crée les tables si elles n'existent pas."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            # Table principale des clips
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS clips (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    path TEXT UNIQUE NOT NULL,
                    duration_seconds REAL,
                    duration_frames INTEGER,
                    width INTEGER,
                    height INTEGER,
                    fps REAL,
                    timebase INTEGER,
                    ntsc BOOLEAN,
                    timecode TEXT,
                    audio_channels INTEGER,
                    file_size_bytes INTEGER,
                    created_at TEXT,
                    indexed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    -- Métadonnées de production
                    scene TEXT,
                    shot TEXT,
                    take TEXT,
                    camera TEXT,
                    cadreur TEXT,
                    day TEXT,
                    note TEXT,
                    good BOOLEAN DEFAULT FALSE,
                    label_color TEXT
                )
            """)

            # Table des métadonnées additionnelles
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS metadata (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    clip_id INTEGER NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT,
                    FOREIGN KEY (clip_id) REFERENCES clips(id) ON DELETE CASCADE,
                    UNIQUE (clip_id, key)
                )
            """)

            # Table des exports XML
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS exports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_name TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    clips_count INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Index pour recherche rapide
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clips_name ON clips(name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clips_camera ON clips(camera)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clips_day ON clips(day)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clips_scene ON clips(scene)")

            conn.commit()

    def index_file(
        self,
        file_path: str,
        metadata: Optional[Dict] = None,
    ) -> Optional[int]:
        """
        Indexe un fichier média.

        Args:
            file_path: Chemin du fichier
            metadata: Métadonnées de production (scene, shot, camera, etc.)

        Returns:
            ID du clip indexé ou None si erreur
        """
        path = Path(file_path)
        if not path.exists():
            return None

        # Extraire les métadonnées média
        media_info = get_media_info(file_path)

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            # Vérifier si déjà indexé
            cursor.execute("SELECT id FROM clips WHERE path = ?", (str(path),))
            existing = cursor.fetchone()

            if existing:
                # Mettre à jour
                clip_id = existing[0]
                self._update_clip(cursor, clip_id, path, media_info, metadata)
            else:
                # Créer nouveau
                clip_id = self._insert_clip(cursor, path, media_info, metadata)

            conn.commit()
            return clip_id

    def _insert_clip(
        self,
        cursor,
        path: Path,
        media_info,
        metadata: Optional[Dict],
    ) -> int:
        """Insère un nouveau clip."""
        stat = path.stat()

        cursor.execute("""
            INSERT INTO clips (
                name, path, duration_seconds, duration_frames,
                width, height, fps, timebase, ntsc, timecode,
                audio_channels, file_size_bytes, created_at,
                scene, shot, take, camera, cadreur, day, note, good, label_color
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            path.name,
            str(path),
            media_info.duration_seconds if media_info else None,
            media_info.duration_frames if media_info else None,
            media_info.width if media_info else None,
            media_info.height if media_info else None,
            media_info.fps if media_info else None,
            media_info.timebase if media_info else 24,
            media_info.ntsc if media_info else False,
            media_info.timecode if media_info else None,
            media_info.audio_channels if media_info else 0,
            stat.st_size,
            datetime.fromtimestamp(stat.st_ctime).isoformat(),
            metadata.get("scene") if metadata else None,
            metadata.get("shot") if metadata else None,
            metadata.get("take") if metadata else None,
            metadata.get("camera") if metadata else None,
            metadata.get("cadreur") if metadata else None,
            metadata.get("day") if metadata else None,
            metadata.get("note") if metadata else None,
            metadata.get("good", False) if metadata else False,
            metadata.get("label_color") if metadata else None,
        ))

        return cursor.lastrowid

    def _update_clip(
        self,
        cursor,
        clip_id: int,
        path: Path,
        media_info,
        metadata: Optional[Dict],
    ):
        """Met à jour un clip existant."""
        updates = ["indexed_at = CURRENT_TIMESTAMP"]
        params = []

        if media_info:
            updates.extend([
                "duration_seconds = ?",
                "duration_frames = ?",
                "width = ?",
                "height = ?",
                "fps = ?",
                "timebase = ?",
                "ntsc = ?",
                "timecode = ?",
                "audio_channels = ?",
            ])
            params.extend([
                media_info.duration_seconds,
                media_info.duration_frames,
                media_info.width,
                media_info.height,
                media_info.fps,
                media_info.timebase,
                media_info.ntsc,
                media_info.timecode,
                media_info.audio_channels,
            ])

        if metadata:
            for key in ["scene", "shot", "take", "camera", "cadreur", "day", "note", "label_color"]:
                if key in metadata:
                    updates.append(f"{key} = ?")
                    params.append(metadata[key])
            if "good" in metadata:
                updates.append("good = ?")
                params.append(metadata["good"])

        params.append(clip_id)
        cursor.execute(
            f"UPDATE clips SET {', '.join(updates)} WHERE id = ?",
            params
        )

    def index_folder(
        self,
        folder_path: str,
        extensions: List[str] = None,
        default_metadata: Optional[Dict] = None,
    ) -> Dict:
        """
        Indexe tous les fichiers média d'un dossier.

        Args:
            folder_path: Dossier à scanner
            extensions: Extensions à inclure
            default_metadata: Métadonnées par défaut à appliquer

        Returns:
            Rapport d'indexation
        """
        if extensions is None:
            extensions = [".mov", ".mp4", ".mxf", ".r3d", ".braw", ".avi", ".mkv"]

        folder = Path(folder_path)
        report = {
            "folder": str(folder),
            "indexed": 0,
            "failed": 0,
            "errors": [],
        }

        for ext in extensions:
            for file_path in folder.rglob(f"*{ext}"):
                try:
                    clip_id = self.index_file(str(file_path), default_metadata)
                    if clip_id:
                        report["indexed"] += 1
                    else:
                        report["failed"] += 1
                except Exception as e:
                    report["failed"] += 1
                    report["errors"].append(f"{file_path.name}: {str(e)}")

            # Aussi en majuscules
            for file_path in folder.rglob(f"*{ext.upper()}"):
                try:
                    clip_id = self.index_file(str(file_path), default_metadata)
                    if clip_id:
                        report["indexed"] += 1
                except:
                    pass

        return report

    def search(
        self,
        name: Optional[str] = None,
        camera: Optional[str] = None,
        day: Optional[str] = None,
        scene: Optional[str] = None,
        good_only: bool = False,
        limit: int = 100,
    ) -> List[Dict]:
        """
        Recherche des clips selon critères.

        Returns:
            Liste des clips correspondants
        """
        conditions = []
        params = []

        if name:
            conditions.append("name LIKE ?")
            params.append(f"%{name}%")
        if camera:
            conditions.append("camera = ?")
            params.append(camera)
        if day:
            conditions.append("day = ?")
            params.append(day)
        if scene:
            conditions.append("scene = ?")
            params.append(scene)
        if good_only:
            conditions.append("good = 1")

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute(f"""
                SELECT * FROM clips
                {where_clause}
                ORDER BY name
                LIMIT ?
            """, params + [limit])

            return [dict(row) for row in cursor.fetchall()]

    def get_clip(self, clip_id: int) -> Optional[Dict]:
        """Retourne un clip par son ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM clips WHERE id = ?", (clip_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_clip_metadata(self, clip_id: int, metadata: Dict) -> bool:
        """Met à jour les métadonnées d'un clip."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            updates = []
            params = []

            for key in ["scene", "shot", "take", "camera", "cadreur", "day", "note", "label_color"]:
                if key in metadata:
                    updates.append(f"{key} = ?")
                    params.append(metadata[key])

            if "good" in metadata:
                updates.append("good = ?")
                params.append(metadata["good"])

            if not updates:
                return False

            params.append(clip_id)
            cursor.execute(
                f"UPDATE clips SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def get_statistics(self) -> Dict:
        """Retourne des statistiques sur l'index."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) FROM clips")
            total_clips = cursor.fetchone()[0]

            cursor.execute("SELECT SUM(file_size_bytes) FROM clips")
            total_size = cursor.fetchone()[0] or 0

            cursor.execute("SELECT SUM(duration_seconds) FROM clips")
            total_duration = cursor.fetchone()[0] or 0

            cursor.execute("SELECT DISTINCT camera FROM clips WHERE camera IS NOT NULL")
            cameras = [row[0] for row in cursor.fetchall()]

            cursor.execute("SELECT DISTINCT day FROM clips WHERE day IS NOT NULL")
            days = [row[0] for row in cursor.fetchall()]

            cursor.execute("SELECT COUNT(*) FROM clips WHERE good = 1")
            good_count = cursor.fetchone()[0]

            return {
                "total_clips": total_clips,
                "total_size_bytes": total_size,
                "total_size_gb": round(total_size / (1024**3), 2),
                "total_duration_seconds": total_duration,
                "total_duration_hours": round(total_duration / 3600, 2),
                "cameras": cameras,
                "days": days,
                "good_clips": good_count,
            }

    def log_export(self, project_name: str, output_path: str, clips_count: int):
        """Enregistre un export XML dans l'historique."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO exports (project_name, output_path, clips_count)
                VALUES (?, ?, ?)
            """, (project_name, output_path, clips_count))
            conn.commit()

    def get_export_history(self, limit: int = 20) -> List[Dict]:
        """Retourne l'historique des exports."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM exports
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,))
            return [dict(row) for row in cursor.fetchall()]
