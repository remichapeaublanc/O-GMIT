"""
O-GMIT B4 Edit - Database Manager
=================================
Gestionnaire centralisé des connexions aux bases de données.

B4 Edit lit les données des briques B1, B2 et B3 en lecture seule.
Aucune écriture n'est effectuée sur ces bases externes.

Architecture:
    files_index.db  - B1 Backup - Fichiers transférés
    prep_files.db   - B2 Prep - Proxies et tâches de préparation
    notes_b3.db     - B3 Notes - Notes terrain

Version: 1.0.0
Date: 2025-12-29
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class DatabaseManager:
    """
    Gestionnaire centralisé des connexions aux bases B1/B2/B3.

    IMPORTANT: Toutes les connexions sont en lecture seule.
    B4 ne modifie jamais les données des autres briques.

    Usage:
        db = DatabaseManager()  # Utilise les chemins depuis config
        db = DatabaseManager(
            b1_path="/path/to/files_index.db",
            b2_path="/path/to/prep_files.db",
            b3_path="/path/to/notes_b3.db"
        )

        # Accès aux données
        files = db.get_b1_files(task_id=123)
        proxies = db.get_b2_proxies(task_id=123)
        notes = db.get_b3_notes(day="J01")
    """

    def __init__(
        self,
        b1_path: Optional[str] = None,
        b1_tasks_path: Optional[str] = None,
        b2_path: Optional[str] = None,
        b2_tasks_path: Optional[str] = None,
        b3_path: Optional[str] = None
    ):
        """
        Initialise les chemins des bases de données.

        Args:
            b1_path: Chemin vers files_index.db (B1)
            b1_tasks_path: Chemin vers tasks.json (B1) - v3.1.2
            b2_path: Chemin vers prep_files.db (B2 fichiers)
            b2_tasks_path: Chemin vers prep_tasks.db (B2 tâches)
            b3_path: Chemin vers notes_b3.db (B3)
        """
        # Import différé pour éviter import circulaire
        from config import get_edit_config
        config = get_edit_config()

        b1_path = b1_path or config.b1_files_db
        b1_tasks_path = b1_tasks_path or config.b1_tasks_json
        b2_path = b2_path or config.b2_prep_db
        b2_tasks_path = b2_tasks_path or config.b2_tasks_db
        b3_path = b3_path or config.b3_notes_db

        self.b1_path = Path(b1_path)
        self.b1_tasks_path = Path(b1_tasks_path)  # v3.1.2: tasks.json
        self.b2_path = Path(b2_path)
        self.b2_tasks_path = Path(b2_tasks_path)
        self.b3_path = Path(b3_path)

        logger.info(f"DatabaseManager initialized:")
        logger.info(f"  - B1 files_index: {self.b1_path}")
        logger.info(f"  - B1 tasks.json: {self.b1_tasks_path}")
        logger.info(f"  - B2 prep_files: {self.b2_path}")
        logger.info(f"  - B2 prep_tasks: {self.b2_tasks_path}")
        logger.info(f"  - B3 notes: {self.b3_path}")

    # =========================================================================
    # CONNEXIONS (lecture seule)
    # =========================================================================

    @contextmanager
    def _get_connection(self, db_path: Path):
        """
        Crée une connexion SQLite en lecture seule.

        Args:
            db_path: Chemin vers la base de données

        Yields:
            sqlite3.Connection configurée en lecture seule
        """
        if not db_path.exists():
            logger.warning(f"Database not found: {db_path}")
            yield None
            return

        # URI mode avec lecture seule
        uri = f"file:{db_path}?mode=ro"
        conn = None
        try:
            conn = sqlite3.connect(uri, uri=True)
            conn.row_factory = sqlite3.Row
            yield conn
        except sqlite3.Error as e:
            logger.error(f"Database error ({db_path}): {e}")
            yield None
        finally:
            if conn:
                conn.close()

    def _execute_query(
        self,
        db_path: Path,
        query: str,
        params: tuple = ()
    ) -> List[Dict[str, Any]]:
        """
        Exécute une requête et retourne les résultats.

        Args:
            db_path: Chemin vers la base de données
            query: Requête SQL
            params: Paramètres de la requête

        Returns:
            Liste de dictionnaires (résultats)
        """
        with self._get_connection(db_path) as conn:
            if conn is None:
                return []
            try:
                cursor = conn.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
            except sqlite3.Error as e:
                logger.error(f"Query error: {e}")
                return []

    def _execute_single(
        self,
        db_path: Path,
        query: str,
        params: tuple = ()
    ) -> Optional[Dict[str, Any]]:
        """
        Exécute une requête et retourne un seul résultat.

        Args:
            db_path: Chemin vers la base de données
            query: Requête SQL
            params: Paramètres de la requête

        Returns:
            Dictionnaire ou None
        """
        results = self._execute_query(db_path, query, params)
        return results[0] if results else None

    # =========================================================================
    # B1 BACKUP - files_index.db
    # =========================================================================

    def get_b1_files(self, card_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Récupère les fichiers de B1 Backup.

        Args:
            card_id: Filtrer par ID de carte (optionnel)

        Returns:
            Liste des fichiers
        """
        if card_id:
            query = """
                SELECT * FROM files
                WHERE card_id = ?
                ORDER BY created_at DESC
            """
            return self._execute_query(self.b1_path, query, (card_id,))
        else:
            query = "SELECT * FROM files ORDER BY created_at DESC LIMIT 1000"
            return self._execute_query(self.b1_path, query)

    def get_b1_file_by_hash(self, file_hash: str) -> Optional[Dict[str, Any]]:
        """
        Récupère un fichier par son hash.

        Args:
            file_hash: Hash du fichier (quick_hash)

        Returns:
            Fichier ou None
        """
        query = "SELECT * FROM files WHERE quick_hash = ?"
        return self._execute_single(self.b1_path, query, (file_hash,))

    def get_b1_cards(self) -> List[Dict[str, Any]]:
        """
        Récupère toutes les cartes de B1 (jobs de transfert).

        Returns:
            Liste des cartes avec métadonnées (project_name, shoot_date, camera, cadreur)
        """
        query = "SELECT * FROM cards ORDER BY last_seen DESC"
        return self._execute_query(self.b1_path, query)

    def get_b1_card(self, card_id: str) -> Optional[Dict[str, Any]]:
        """
        Récupère une carte par son ID.

        Args:
            card_id: ID de la carte

        Returns:
            Carte ou None
        """
        query = "SELECT * FROM cards WHERE card_id = ?"
        return self._execute_single(self.b1_path, query, (card_id,))

    def get_b1_cards_by_date(self, shoot_date: str) -> List[Dict[str, Any]]:
        """
        Récupère les cartes pour une date de tournage.

        Args:
            shoot_date: Date de tournage (format YYYY-MM-DD)

        Returns:
            Liste des cartes
        """
        query = "SELECT * FROM cards WHERE shoot_date = ? ORDER BY last_seen DESC"
        return self._execute_query(self.b1_path, query, (shoot_date,))

    def get_b1_files_with_card_info(self, shoot_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Récupère les fichiers B1 avec les informations de leur carte.

        Ne retourne que les fichiers vidéo et audio (rushes).
        Exclut les images (.jpg, .png, etc.) et métadonnées (.xml, .bin, .cube, etc.).

        Args:
            shoot_date: Filtrer par date de tournage (optionnel)

        Returns:
            Liste des fichiers avec métadonnées de carte
        """
        # Filtre extensions vidéo et audio uniquement
        extension_filter = """
            AND (
                LOWER(f.file_path) LIKE '%.mp4'
                OR LOWER(f.file_path) LIKE '%.mov'
                OR LOWER(f.file_path) LIKE '%.mxf'
                OR LOWER(f.file_path) LIKE '%.avi'
                OR LOWER(f.file_path) LIKE '%.r3d'
                OR LOWER(f.file_path) LIKE '%.braw'
                OR LOWER(f.file_path) LIKE '%.mkv'
                OR LOWER(f.file_path) LIKE '%.m4v'
                OR LOWER(f.file_path) LIKE '%.wav'
                OR LOWER(f.file_path) LIKE '%.mp3'
                OR LOWER(f.file_path) LIKE '%.aac'
                OR LOWER(f.file_path) LIKE '%.aiff'
                OR LOWER(f.file_path) LIKE '%.flac'
            )
        """

        if shoot_date:
            query = f"""
                SELECT f.*, c.project_name, c.shoot_date, c.camera, c.cadreur
                FROM files f
                JOIN cards c ON f.card_id = c.card_id
                WHERE c.shoot_date = ?
                {extension_filter}
                ORDER BY f.file_path
            """
            return self._execute_query(self.b1_path, query, (shoot_date,))
        else:
            query = f"""
                SELECT f.*, c.project_name, c.shoot_date, c.camera, c.cadreur
                FROM files f
                JOIN cards c ON f.card_id = c.card_id
                WHERE 1=1
                {extension_filter}
                ORDER BY c.shoot_date DESC, f.file_path
                LIMIT 1000
            """
            return self._execute_query(self.b1_path, query)

    def get_b1_available_days(self) -> List[Dict[str, Any]]:
        """
        Récupère les jours de tournage disponibles avec statistiques.

        Ne compte que les fichiers vidéo et audio (pas les images ni métadonnées).
        Exclut les jours sans rushes vidéo/audio.

        Returns:
            Liste de dictionnaires: [{"day": "2025-12-13", "clips_count": 42, "cameras": ["FX3", "FX6"]}]
        """
        # Extensions vidéo et audio acceptées (rushes)
        # Exclut: .jpg, .png, .tiff, .xml, .bin, .cube, .db, etc.
        query = """
            SELECT
                c.shoot_date as day,
                COUNT(DISTINCT f.id) as clips_count,
                GROUP_CONCAT(DISTINCT c.camera) as cameras,
                GROUP_CONCAT(DISTINCT c.cadreur) as operators
            FROM cards c
            JOIN files f ON f.card_id = c.card_id
            WHERE c.shoot_date IS NOT NULL AND c.shoot_date != ''
              AND (
                LOWER(f.file_path) LIKE '%.mp4'
                OR LOWER(f.file_path) LIKE '%.mov'
                OR LOWER(f.file_path) LIKE '%.mxf'
                OR LOWER(f.file_path) LIKE '%.avi'
                OR LOWER(f.file_path) LIKE '%.r3d'
                OR LOWER(f.file_path) LIKE '%.braw'
                OR LOWER(f.file_path) LIKE '%.mkv'
                OR LOWER(f.file_path) LIKE '%.m4v'
                OR LOWER(f.file_path) LIKE '%.wav'
                OR LOWER(f.file_path) LIKE '%.mp3'
                OR LOWER(f.file_path) LIKE '%.aac'
                OR LOWER(f.file_path) LIKE '%.aiff'
                OR LOWER(f.file_path) LIKE '%.flac'
              )
            GROUP BY c.shoot_date
            HAVING clips_count > 0
            ORDER BY c.shoot_date DESC
        """
        return self._execute_query(self.b1_path, query)

    def get_b1_available_cameras(self) -> List[Dict[str, Any]]:
        """
        Récupère les caméras disponibles avec statistiques.

        Ne compte que les fichiers vidéo et audio (pas les images ni métadonnées).

        Returns:
            Liste de dictionnaires: [{"camera": "FX3", "clips_count": 25, "days": ["2025-12-13"]}]
        """
        query = """
            SELECT
                c.camera,
                COUNT(DISTINCT f.id) as clips_count,
                GROUP_CONCAT(DISTINCT c.shoot_date) as days
            FROM cards c
            JOIN files f ON f.card_id = c.card_id
            WHERE c.camera IS NOT NULL AND c.camera != ''
              AND (
                LOWER(f.file_path) LIKE '%.mp4'
                OR LOWER(f.file_path) LIKE '%.mov'
                OR LOWER(f.file_path) LIKE '%.mxf'
                OR LOWER(f.file_path) LIKE '%.avi'
                OR LOWER(f.file_path) LIKE '%.r3d'
                OR LOWER(f.file_path) LIKE '%.braw'
                OR LOWER(f.file_path) LIKE '%.mkv'
                OR LOWER(f.file_path) LIKE '%.m4v'
                OR LOWER(f.file_path) LIKE '%.wav'
                OR LOWER(f.file_path) LIKE '%.mp3'
                OR LOWER(f.file_path) LIKE '%.aac'
                OR LOWER(f.file_path) LIKE '%.aiff'
                OR LOWER(f.file_path) LIKE '%.flac'
              )
            GROUP BY c.camera
            HAVING clips_count > 0
            ORDER BY c.camera
        """
        return self._execute_query(self.b1_path, query)

    def get_b1_operators_from_tasks(self) -> Dict[str, List[str]]:
        """
        v3.1.2: Récupère les opérateurs depuis tasks.json (source de vérité).

        tasks.json contient les jobs B1 avec le cadreur correct, même après
        modification manuelle. files_index.db peut être désynchronisé.

        Returns:
            Dict {day: [operators]} - Ex: {"2026-01-08": ["REMI", "JULES", "JULES-70"]}
        """
        if not self.b1_tasks_path.exists():
            logger.warning(f"tasks.json not found: {self.b1_tasks_path}")
            return {}

        try:
            with open(self.b1_tasks_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            operators_by_day: Dict[str, set] = {}

            for job in data.get("jobs", []):
                shoot_date = job.get("shoot_date")
                cadreur = job.get("cadreur")

                if not shoot_date or not cadreur:
                    continue

                # Ignorer les jobs archivés sans fichiers ou en erreur
                status = job.get("status", "")
                if status in ("FAILED", "CANCELLED"):
                    continue

                if shoot_date not in operators_by_day:
                    operators_by_day[shoot_date] = set()
                operators_by_day[shoot_date].add(cadreur)

            # Convertir sets en listes triées
            return {day: sorted(list(ops)) for day, ops in operators_by_day.items()}

        except Exception as e:
            logger.error(f"Error reading tasks.json: {e}")
            return {}

    def get_b1_clips_by_operator_day(self) -> Dict[str, Dict[str, int]]:
        """
        Récupère le nombre de clips par opérateur pour chaque jour.

        v3.1.0: Pour affichage dynamique du nombre de clips selon opérateurs sélectionnés.
        v3.1.2: Utilise tasks.json pour les noms d'opérateurs (source de vérité).
                files_index.db peut avoir des opérateurs obsolètes après modification.

        Returns:
            Dict {day: {operator: clips_count}}
            Ex: {"2026-01-08": {"REMI": 45, "JULES": 23, "JULES-70": 10}}
        """
        # v3.1.2: Charger le mapping job_id → cadreur depuis tasks.json
        job_to_operator: Dict[str, str] = {}
        if self.b1_tasks_path.exists():
            try:
                with open(self.b1_tasks_path, 'r', encoding='utf-8') as f:
                    tasks_data = json.load(f)
                for job in tasks_data.get("jobs", []):
                    job_id = job.get("id", "")
                    cadreur = job.get("cadreur", "")
                    if job_id and cadreur:
                        job_to_operator[job_id] = cadreur
            except Exception as e:
                logger.warning(f"Could not load tasks.json for operator mapping: {e}")

        # Requête SQL pour obtenir les clips par card_id et jour
        query = """
            SELECT
                c.card_id,
                c.shoot_date as day,
                c.cadreur as db_operator,
                COUNT(DISTINCT f.id) as clips_count
            FROM cards c
            JOIN files f ON f.card_id = c.card_id
            WHERE c.shoot_date IS NOT NULL AND c.shoot_date != ''
              AND (
                LOWER(f.file_path) LIKE '%.mp4'
                OR LOWER(f.file_path) LIKE '%.mov'
                OR LOWER(f.file_path) LIKE '%.mxf'
                OR LOWER(f.file_path) LIKE '%.avi'
                OR LOWER(f.file_path) LIKE '%.r3d'
                OR LOWER(f.file_path) LIKE '%.braw'
                OR LOWER(f.file_path) LIKE '%.mkv'
                OR LOWER(f.file_path) LIKE '%.m4v'
                OR LOWER(f.file_path) LIKE '%.wav'
                OR LOWER(f.file_path) LIKE '%.mp3'
                OR LOWER(f.file_path) LIKE '%.aac'
                OR LOWER(f.file_path) LIKE '%.aiff'
                OR LOWER(f.file_path) LIKE '%.flac'
              )
            GROUP BY c.card_id, c.shoot_date
            HAVING clips_count > 0
            ORDER BY c.shoot_date DESC
        """
        rows = self._execute_query(self.b1_path, query)

        result: Dict[str, Dict[str, int]] = {}
        for row in rows:
            card_id = row.get("card_id", "")
            day = row.get("day", "")
            db_operator = row.get("db_operator", "")
            count = row.get("clips_count", 0)

            if not day:
                continue

            # v3.1.2: Extraire le job_id du card_id (format: job_xxx_hash_signature)
            # Le card_id commence par job_id (ex: job_1767841253_31d1bf53_58265fa0d65916fc)
            # Le job_id est job_1767841253_31d1bf53
            operator = db_operator  # fallback
            if card_id and job_to_operator:
                # Chercher le job_id correspondant dans le mapping
                for job_id, op in job_to_operator.items():
                    if card_id.startswith(job_id):
                        operator = op
                        break

            if operator:
                if day not in result:
                    result[day] = {}
                if operator not in result[day]:
                    result[day][operator] = 0
                result[day][operator] += count

        return result

    # =========================================================================
    # B2 PREP - prep_files.db
    # =========================================================================

    def get_b2_proxies(self, task_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Récupère les proxies de B2 Prep.

        Args:
            task_id: Filtrer par ID de tâche (optionnel)

        Returns:
            Liste des proxies
        """
        if task_id:
            query = """
                SELECT * FROM proxies
                WHERE task_id = ?
                ORDER BY created_at DESC
            """
            return self._execute_query(self.b2_path, query, (task_id,))
        else:
            query = "SELECT * FROM proxies ORDER BY created_at DESC LIMIT 1000"
            return self._execute_query(self.b2_path, query)

    def get_b2_proxy_by_source(self, source_hash: str) -> Optional[Dict[str, Any]]:
        """
        Récupère un proxy par le hash du fichier source.

        Args:
            source_hash: Hash SHA256 du fichier source

        Returns:
            Proxy ou None
        """
        query = "SELECT * FROM proxies WHERE source_hash = ?"
        return self._execute_single(self.b2_path, query, (source_hash,))

    def get_b2_files(self, task_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Récupère les fichiers indexés de B2.

        Args:
            task_id: Filtrer par ID de tâche (optionnel)

        Returns:
            Liste des fichiers
        """
        if task_id:
            query = "SELECT * FROM files WHERE task_id = ? ORDER BY id"
            return self._execute_query(self.b2_path, query, (task_id,))
        else:
            query = "SELECT * FROM files ORDER BY id LIMIT 1000"
            return self._execute_query(self.b2_path, query)

    def get_b2_files_by_classification(
        self,
        task_id: Optional[int] = None,
        classification: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Récupère les fichiers B2 filtrés par classification FFprobe.

        Args:
            task_id: Filtrer par ID de tâche (optionnel)
            classification: VIDEO_MASTER, AUDIO, PHOTO, etc. (optionnel)

        Returns:
            Liste des fichiers
        """
        conditions = []
        params = []

        if task_id:
            conditions.append("task_id = ?")
            params.append(task_id)
        if classification:
            conditions.append("classification = ?")
            params.append(classification)

        where_clause = " AND ".join(conditions) if conditions else "1=1"
        query = f"""
            SELECT * FROM files
            WHERE {where_clause}
            ORDER BY id
            LIMIT 1000
        """
        return self._execute_query(self.b2_path, query, tuple(params))

    # =========================================================================
    # B2 PREP - prep_tasks.db (tâches)
    # =========================================================================

    def get_b2_tasks(self, shoot_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Récupère les tâches B2 avec leurs statistiques par type de fichier.

        Args:
            shoot_date: Filtrer par date de tournage (optionnel)

        Returns:
            Liste des tâches avec compteurs
        """
        if shoot_date:
            query = """
                SELECT * FROM tasks
                WHERE shoot_date = ?
                ORDER BY created_at DESC
            """
            return self._execute_query(self.b2_tasks_path, query, (shoot_date,))
        else:
            query = "SELECT * FROM tasks ORDER BY shoot_date DESC, created_at DESC LIMIT 100"
            return self._execute_query(self.b2_tasks_path, query)

    def get_b2_available_days(self) -> List[Dict[str, Any]]:
        """
        Récupère les jours disponibles depuis B2 avec décompte par classification.

        Utilise les compteurs pré-calculés dans tasks (files_video_master, files_audio, etc.)

        Returns:
            Liste: [{"day": "2025-12-21", "video_count": 5, "audio_count": 0, "cameras": [...]}]
        """
        query = """
            SELECT
                shoot_date as day,
                SUM(files_video_master) as video_count,
                SUM(files_audio) as audio_count,
                SUM(files_photo) as photo_count,
                GROUP_CONCAT(DISTINCT camera_name) as cameras,
                COUNT(*) as tasks_count
            FROM tasks
            WHERE shoot_date IS NOT NULL AND shoot_date != ''
            GROUP BY shoot_date
            ORDER BY shoot_date DESC
        """
        return self._execute_query(self.b2_tasks_path, query)

    def get_b2_available_cameras(self) -> List[Dict[str, Any]]:
        """
        Récupère les caméras disponibles depuis B2 avec décompte par classification.

        Returns:
            Liste: [{"camera": "FX3", "video_count": 10, "days": [...]}]
        """
        query = """
            SELECT
                camera_name as camera,
                SUM(files_video_master) as video_count,
                SUM(files_audio) as audio_count,
                GROUP_CONCAT(DISTINCT shoot_date) as days,
                COUNT(*) as tasks_count
            FROM tasks
            WHERE camera_name IS NOT NULL AND camera_name != ''
            GROUP BY camera_name
            ORDER BY camera_name
        """
        return self._execute_query(self.b2_tasks_path, query)

    def get_b2_files_for_day(
        self,
        shoot_date: str,
        classification: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Récupère les fichiers B2 pour un jour de tournage avec chemin absolu.

        Joint les tables prep_tasks.db et prep_files.db pour obtenir
        les fichiers avec leur absolute_path et les métadonnées de tâche.

        Args:
            shoot_date: Date de tournage (format YYYY-MM-DD)
            classification: Filtrer par classification (VIDEO_MASTER, AUDIO, etc.)

        Returns:
            Liste des fichiers avec absolute_path et métadonnées
        """
        # 1. Récupérer les task_id pour ce jour depuis prep_tasks.db
        tasks_query = """
            SELECT id, source_path, camera_name, operator_name, shoot_date
            FROM tasks
            WHERE shoot_date = ?
        """
        tasks = self._execute_query(self.b2_tasks_path, tasks_query, (shoot_date,))

        if not tasks:
            logger.debug(f"No B2 tasks found for day {shoot_date}")
            return []

        task_ids = [t["id"] for t in tasks]
        task_info = {t["id"]: t for t in tasks}

        # 2. Récupérer les fichiers depuis prep_files.db
        placeholders = ",".join(["?" for _ in task_ids])
        classification_filter = ""
        params = task_ids

        if classification:
            classification_filter = "AND classification = ?"
            params = task_ids + [classification]

        files_query = f"""
            SELECT
                id,
                task_id,
                filename,
                relative_path,
                absolute_path,
                file_size,
                file_hash,
                classification,
                duration_ms,
                width,
                height,
                framerate,
                codec_name,
                timecode_start,
                timecode_source,
                timecode_metadata,
                timecode_ltc,
                ltc_channel,
                datetime_recorded,
                audio_channels,
                audio_sample_rate,
                file_created_at
            FROM files
            WHERE task_id IN ({placeholders})
            {classification_filter}
            ORDER BY task_id, filename
        """
        files = self._execute_query(self.b2_path, files_query, tuple(params))

        # 3. Enrichir chaque fichier avec les métadonnées de tâche
        result = []
        for f in files:
            task_data = task_info.get(f["task_id"], {})
            # v3.0.4: Déterminer le type de média depuis classification
            classification = f.get("classification", "")
            is_audio_only = (classification == "AUDIO")
            result.append({
                **f,
                "camera": task_data.get("camera_name", ""),
                "operator": task_data.get("operator_name", ""),
                "shoot_date": task_data.get("shoot_date", shoot_date),
                "source_path": task_data.get("source_path", ""),
                "is_audio_only": is_audio_only,
                # Champs timecode additionnels pour priorité (v4.2.1 B2)
                "timecode_source": f.get("timecode_source", ""),
                "timecode_metadata": f.get("timecode_metadata", ""),
                "timecode_ltc": f.get("timecode_ltc", ""),
                # v4.2.2: Canal contenant le signal LTC
                "ltc_channel": f.get("ltc_channel"),
            })

        logger.debug(f"Found {len(result)} B2 files for day {shoot_date}")
        return result

    # =========================================================================
    # B3 NOTES - notes_b3.db
    # =========================================================================

    def get_b3_notes(
        self,
        day: Optional[str] = None,
        camera: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Récupère les notes de B3 Notes.

        Args:
            day: Filtrer par jour (ex: "J01")
            camera: Filtrer par caméra (ex: "A")

        Returns:
            Liste des notes
        """
        conditions = []
        params = []

        if day:
            conditions.append("day = ?")
            params.append(day)
        if camera:
            conditions.append("camera = ?")
            params.append(camera)

        if conditions:
            where_clause = " AND ".join(conditions)
            query = f"""
                SELECT * FROM notes
                WHERE {where_clause}
                ORDER BY created_at DESC
            """
        else:
            query = "SELECT * FROM notes ORDER BY created_at DESC LIMIT 1000"

        return self._execute_query(self.b3_path, query, tuple(params))

    def get_b3_note(self, note_id: str) -> Optional[Dict[str, Any]]:
        """
        Récupère une note par son ID.

        Args:
            note_id: ID de la note (UUID)

        Returns:
            Note ou None
        """
        query = "SELECT * FROM notes WHERE id = ?"
        return self._execute_single(self.b3_path, query, (note_id,))

    def get_b3_notes_for_file(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Récupère les notes liées à un fichier.

        Args:
            file_path: Chemin du fichier

        Returns:
            Liste des notes
        """
        query = """
            SELECT n.* FROM notes n
            JOIN notes_file_links nfl ON n.id = nfl.note_id
            WHERE nfl.file_path = ?
            ORDER BY n.created_at DESC
        """
        return self._execute_query(self.b3_path, query, (file_path,))

    def get_b3_notes_for_task(self, task_id: int) -> List[Dict[str, Any]]:
        """
        Récupère les notes liées à une tâche.

        Args:
            task_id: ID de la tâche

        Returns:
            Liste des notes
        """
        query = """
            SELECT n.* FROM notes n
            JOIN notes_task_links ntl ON n.id = ntl.note_id
            WHERE ntl.task_id = ?
            ORDER BY n.created_at DESC
        """
        return self._execute_query(self.b3_path, query, (task_id,))

    def get_notes_for_day(self, shoot_date: str) -> List[Dict[str, Any]]:
        """
        v3.0.9: Récupère les notes B3 pour une date de tournage.

        Retourne les champs nécessaires au matching:
        - id, content, rating
        - operator (cadreur qui a pris la note)
        - camera (caméra de référence)
        - time ou time_of_day (heure de la note pour matching temporel)

        Args:
            shoot_date: Date de tournage (format YYYY-MM-DD)

        Returns:
            Liste des notes avec champs pour matching
        """
        # B3 stocke les notes avec day au format YYYY-MM-DD
        # Note: On inclut les notes archivées car l'archivage B3 est journalier
        # v3.0.10: FIX - L'heure est dans la colonne 'time', pas 'time_of_day'
        # v3.0.13: Ajout other_operators et competitors pour format enrichi
        query = """
            SELECT
                id,
                content,
                rating,
                operator,
                camera,
                time,
                day as shoot_date,
                created_at,
                other_operators,
                competitors
            FROM notes
            WHERE day = ?
              AND deleted = 0
            ORDER BY time ASC, created_at ASC
        """
        return self._execute_query(self.b3_path, query, (shoot_date,))

    def get_b3_notes_counts_by_day(self) -> Dict[str, Dict[str, Any]]:
        """
        v3.2.1: Récupère le nombre de notes par jour avec détail par opérateur.

        Returns:
            Dict {day: {"total": int, "by_operator": {operator: count}}}
            Ex: {"2026-01-08": {"total": 17, "by_operator": {"REMI": 10, "JULES": 7}}}
        """
        result: Dict[str, Dict[str, Any]] = {}

        # Requête pour compter les notes par jour et opérateur
        query = """
            SELECT
                day,
                operator,
                COUNT(*) as count
            FROM notes
            WHERE deleted = 0
              AND day IS NOT NULL
              AND day != ''
            GROUP BY day, operator
            ORDER BY day, operator
        """

        try:
            rows = self._execute_query(self.b3_path, query, ())
            for row in rows:
                day = row.get("day", "")
                operator = row.get("operator", "") or "UNKNOWN"
                count = row.get("count", 0)

                if day not in result:
                    result[day] = {"total": 0, "by_operator": {}}

                result[day]["total"] += count
                result[day]["by_operator"][operator] = count

        except Exception as e:
            logger.warning(f"Could not get B3 notes counts: {e}")

        return result

    # =========================================================================
    # HEALTH CHECK
    # =========================================================================

    def check_databases(self) -> Dict[str, Any]:
        """
        Vérifie l'état des connexions aux bases de données.

        Returns:
            Dictionnaire avec l'état de chaque base
        """
        status = {
            "b1_files_index": {
                "path": str(self.b1_path),
                "exists": self.b1_path.exists(),
                "accessible": False,
                "tables": []
            },
            "b2_prep_files": {
                "path": str(self.b2_path),
                "exists": self.b2_path.exists(),
                "accessible": False,
                "tables": []
            },
            "b2_prep_tasks": {
                "path": str(self.b2_tasks_path),
                "exists": self.b2_tasks_path.exists(),
                "accessible": False,
                "tables": []
            },
            "b3_notes": {
                "path": str(self.b3_path),
                "exists": self.b3_path.exists(),
                "accessible": False,
                "tables": []
            }
        }

        # Vérifier chaque base
        for key, db_path in [
            ("b1_files_index", self.b1_path),
            ("b2_prep_files", self.b2_path),
            ("b2_prep_tasks", self.b2_tasks_path),
            ("b3_notes", self.b3_path)
        ]:
            if not db_path.exists():
                continue

            tables = self._execute_query(
                db_path,
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            if tables:
                status[key]["accessible"] = True
                status[key]["tables"] = [t["name"] for t in tables]

        return status


# =============================================================================
# INSTANCE GLOBALE (SINGLETON)
# =============================================================================

_db_instance: Optional[DatabaseManager] = None


def get_db(
    b1_path: Optional[str] = None,
    b2_path: Optional[str] = None,
    b2_tasks_path: Optional[str] = None,
    b3_path: Optional[str] = None
) -> DatabaseManager:
    """
    Retourne l'instance singleton du DatabaseManager.

    Args:
        b1_path: Chemin vers files_index.db (ignoré si instance existe)
        b2_path: Chemin vers prep_files.db (ignoré si instance existe)
        b2_tasks_path: Chemin vers prep_tasks.db (ignoré si instance existe)
        b3_path: Chemin vers notes_b3.db (ignoré si instance existe)

    Returns:
        Instance de DatabaseManager
    """
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseManager(b1_path, b2_path, b2_tasks_path, b3_path)
    return _db_instance


def reset_db():
    """Réinitialise l'instance singleton (pour les tests)."""
    global _db_instance
    _db_instance = None


# Export public
__all__ = [
    "DatabaseManager",
    "get_db",
    "reset_db",
]
