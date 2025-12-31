"""
O-GMIT B2 Prep - Worker API Client
==================================
Client HTTP pour communiquer avec l'API Prep.

Version: 3.0.0
Date: 2025-12-13
"""

import logging
import time
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)


@dataclass
class TaskInfo:
    """Informations d'une tâche."""
    id: int
    b1_job_id: str
    project_name: str
    source_path: str
    operator_name: Optional[str]
    camera_name: Optional[str]
    status: str
    files_video_master: int
    proxies_total: int
    proxies_completed: int


@dataclass
class FileInfo:
    """Informations d'un fichier."""
    id: int
    task_id: int
    filename: str
    absolute_path: str
    file_size: int
    classification: str
    duration_ms: Optional[int]
    width: Optional[int]
    height: Optional[int]


class PrepAPIClient:
    """
    Client HTTP pour l'API de B2 Prep.

    Endpoints principaux:
    - /api/workers/{id}/claim
    - /api/workers/{id}/release
    - /api/workers/{id}/claim-file
    - /api/proxy/result
    """

    def __init__(self, base_url: str, worker_id: int):
        """
        Initialise le client.

        Args:
            base_url: URL de l'API (ex: http://ogmit-prep-api:9002)
            worker_id: ID du worker (1, 2, ou 3)
        """
        self.base_url = base_url.rstrip("/")
        self.worker_id = worker_id
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "User-Agent": f"PrepWorker/{worker_id}"
        })

    # =========================================================================
    # TÂCHES
    # =========================================================================

    def claim_task(self) -> Optional[TaskInfo]:
        """
        Réclame la prochaine tâche disponible.

        Cette opération est ATOMIQUE - pas de race condition.

        Returns:
            TaskInfo si tâche assignée, None sinon
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/workers/{self.worker_id}/claim",
                timeout=10
            )

            if resp.status_code != 200:
                logger.debug(f"Claim: status {resp.status_code}")
                return None

            data = resp.json()

            if data.get("status") == "no_task":
                logger.debug("Claim: no task available")
                return None

            if data.get("status") == "claimed":
                task_data = data.get("task", {})
                return TaskInfo(
                    id=task_data["id"],
                    b1_job_id=task_data.get("b1_job_id", ""),
                    project_name=task_data.get("project_name", ""),
                    source_path=task_data.get("source_path", ""),
                    operator_name=task_data.get("operator_name"),
                    camera_name=task_data.get("camera_name"),
                    status=task_data.get("status", ""),
                    files_video_master=task_data.get("files_video_master", 0),
                    proxies_total=task_data.get("proxies_total", 0),
                    proxies_completed=task_data.get("proxies_completed", 0),
                )

        except Exception as e:
            logger.error(f"Claim task error: {e}")

        return None

    def release_task(self, error: Optional[str] = None) -> bool:
        """
        Libère la tâche actuelle.

        Utilise un retry avec backoff exponentiel pour gérer les indisponibilités
        temporaires de l'API (ex: redémarrage).

        Args:
            error: Message d'erreur si échec

        Returns:
            True si libération réussie
        """
        max_retries = 5
        params = {"error": error} if error else {}

        for attempt in range(max_retries):
            try:
                resp = self.session.post(
                    f"{self.base_url}/api/workers/{self.worker_id}/release",
                    params=params,
                    timeout=10
                )
                if resp.status_code == 200:
                    return True
                else:
                    logger.warning(f"Release task failed with status {resp.status_code}")
            except Exception as e:
                wait_time = min(2 ** attempt, 30)  # 1, 2, 4, 8, 16, max 30s
                logger.warning(
                    f"Release task error (attempt {attempt + 1}/{max_retries}): {e}. "
                    f"Retry in {wait_time}s..."
                )
                if attempt < max_retries - 1:
                    time.sleep(wait_time)

        logger.error(f"Release task failed after {max_retries} attempts")
        return False

    # =========================================================================
    # FICHIERS
    # =========================================================================

    def claim_file(self, task_id: int) -> Optional[Dict[str, Any]]:
        """
        Réclame le prochain fichier d'une tâche.

        Returns:
            Dict avec queue_id et file info, ou None
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/workers/{self.worker_id}/claim-file",
                params={"task_id": task_id},
                timeout=10
            )

            if resp.status_code != 200:
                return None

            data = resp.json()

            if data.get("status") == "no_file":
                return None

            if data.get("status") == "claimed":
                return {
                    "queue_id": data.get("queue_id"),
                    "file": data.get("file")
                }

        except Exception as e:
            logger.error(f"Claim file error: {e}")

        return None

    def get_task_files(self, task_id: int, classification: str = "VIDEO_MASTER") -> List[FileInfo]:
        """
        Récupère les fichiers d'une tâche.

        Args:
            task_id: ID de la tâche
            classification: Type de fichiers à récupérer

        Returns:
            Liste des fichiers
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/tasks/{task_id}/files",
                params={"classification": classification},
                timeout=10
            )

            if resp.status_code != 200:
                return []

            data = resp.json()
            files = []

            for f in data.get("files", []):
                files.append(FileInfo(
                    id=f["id"],
                    task_id=f["task_id"],
                    filename=f["filename"],
                    absolute_path=f["absolute_path"],
                    file_size=f.get("file_size", 0),
                    classification=f.get("classification", ""),
                    duration_ms=f.get("duration_ms"),
                    width=f.get("width"),
                    height=f.get("height"),
                ))

            return files

        except Exception as e:
            logger.error(f"Get task files error: {e}")
            return []

    # =========================================================================
    # PROGRESSION
    # =========================================================================

    def update_progress(
        self,
        percent: float,
        speed: float,
        eta_seconds: int,
        file_name: Optional[str] = None
    ) -> bool:
        """
        Met à jour la progression du worker.

        Args:
            percent: Pourcentage (0-100)
            speed: Vitesse d'encodage (1.0 = temps réel)
            eta_seconds: ETA en secondes
            file_name: Nom du fichier en cours

        Returns:
            True si mise à jour réussie
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/workers/{self.worker_id}/progress",
                json={
                    "percent": percent,
                    "speed": speed,
                    "eta_seconds": eta_seconds,
                    "file_name": file_name
                },
                timeout=5
            )
            return resp.status_code == 200

        except Exception as e:
            logger.debug(f"Update progress error: {e}")
            return False

    def heartbeat(self, ffmpeg_pid: Optional[int] = None) -> bool:
        """
        Envoie un heartbeat.

        Args:
            ffmpeg_pid: PID du processus FFmpeg en cours

        Returns:
            True si heartbeat reçu
        """
        try:
            params = {"ffmpeg_pid": ffmpeg_pid} if ffmpeg_pid else {}
            resp = self.session.post(
                f"{self.base_url}/api/workers/{self.worker_id}/heartbeat",
                params=params,
                timeout=5
            )
            return resp.status_code == 200

        except Exception as e:
            logger.debug(f"Heartbeat error: {e}")
            return False

    # =========================================================================
    # PROXY RESULT
    # =========================================================================

    def submit_proxy_result(
        self,
        file_id: int,
        success: bool,
        proxy_size: Optional[int] = None,
        duration_ms: Optional[int] = None,
        speed: Optional[float] = None,
        error: Optional[str] = None
    ) -> bool:
        """
        Soumet le résultat d'une génération proxy.

        Args:
            file_id: ID du fichier source
            success: True si génération réussie
            proxy_size: Taille du proxy en bytes
            duration_ms: Durée de génération en ms
            speed: Vitesse d'encodage
            error: Message d'erreur si échec

        Returns:
            True si soumission réussie
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/proxy/result",
                json={
                    "file_id": file_id,
                    "success": success,
                    "proxy_size": proxy_size,
                    "duration_ms": duration_ms,
                    "speed": speed,
                    "error": error
                },
                timeout=10
            )
            return resp.status_code == 200

        except Exception as e:
            logger.error(f"Submit proxy result error: {e}")
            return False

    # =========================================================================
    # CONFIGURATION
    # =========================================================================

    def get_config(self) -> Optional[Dict[str, Any]]:
        """
        Récupère la configuration globale.

        Returns:
            Dict avec pipeline_mode, global_pause, etc.
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/config",
                timeout=5
            )

            if resp.status_code == 200:
                return resp.json()

        except Exception as e:
            logger.error(f"Get config error: {e}")

        return None

    def get_worker_status(self) -> Optional[Dict[str, Any]]:
        """
        Récupère l'état du worker.

        Returns:
            Dict avec enabled, paused, current_task_id, etc.
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/workers/{self.worker_id}",
                timeout=5
            )

            if resp.status_code == 200:
                return resp.json()

        except Exception as e:
            logger.error(f"Get worker status error: {e}")

        return None

    def get_active_profile(self) -> Optional[Dict[str, Any]]:
        """
        Récupère le profil FFmpeg actif.

        Returns:
            Dict avec id, name, resolution, codec, preset, crf, etc.
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/profiles",
                timeout=5
            )

            if resp.status_code == 200:
                data = resp.json()
                active_id = data.get("active_profile")

                for profile in data.get("profiles", []):
                    if profile["id"] == active_id:
                        return profile

        except Exception as e:
            logger.error(f"Get active profile error: {e}")

        return None

    # =========================================================================
    # HEALTH
    # =========================================================================

    def health_check(self) -> bool:
        """
        Vérifie que l'API est accessible.

        Returns:
            True si API répond
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/health",
                timeout=5
            )
            return resp.status_code == 200

        except Exception:
            return False

    # =========================================================================
    # DÉDUPLICATION (v3.3.0)
    # =========================================================================

    def check_dedup(self, source_hash: str) -> Optional[Dict[str, Any]]:
        """
        Vérifie si un proxy existe déjà pour ce hash source.

        Args:
            source_hash: Hash SHA256 du fichier source

        Returns:
            Dict avec proxy_id et proxy_path si trouvé, None sinon
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/dedup/check",
                params={"hash": source_hash},
                timeout=5
            )

            if resp.status_code == 200:
                data = resp.json()
                if data.get("found"):
                    return {
                        "proxy_id": data.get("proxy_id"),
                        "proxy_path": data.get("proxy_path")
                    }

        except Exception as e:
            logger.debug(f"Check dedup error: {e}")

        return None

    def add_to_dedup_cache(
        self,
        source_hash: str,
        proxy_id: int,
        proxy_path: str,
        source_size: int,
        source_duration_ms: Optional[int] = None
    ) -> bool:
        """
        Ajoute un proxy au cache de déduplication.

        Args:
            source_hash: Hash SHA256 du fichier source
            proxy_id: ID du proxy généré
            proxy_path: Chemin du proxy
            source_size: Taille du fichier source en bytes
            source_duration_ms: Durée du fichier source en ms

        Returns:
            True si ajout réussi
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/dedup/add",
                json={
                    "source_hash": source_hash,
                    "proxy_id": proxy_id,
                    "proxy_path": proxy_path,
                    "source_size": source_size,
                    "source_duration_ms": source_duration_ms
                },
                timeout=10
            )
            return resp.status_code == 200

        except Exception as e:
            logger.error(f"Add to dedup cache error: {e}")
            return False
