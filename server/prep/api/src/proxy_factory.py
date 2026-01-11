"""
O-GMIT Brique 2 - Proxy Factory
================================
Génération de proxies 720p HEVC via FFmpeg VAAPI (Intel GPU).

Commande de référence (VAAPI):
ffmpeg -y -hide_banner \
  -init_hw_device vaapi=hw:/dev/dri/renderD128 \
  -hwaccel vaapi \
  -hwaccel_output_format vaapi \
  -i "INPUT.MXF" \
  -vf "format=nv12,hwupload,scale_vaapi=w=1280:h=720" \
  -c:v hevc_vaapi \
  -profile:v main \
  -g 24 \
  -color_primaries bt2020 \
  -colorspace bt2020nc \
  -color_trc unspecified \
  -tag:v hvc1 \
  -c:a aac -b:a 128k \
  "OUTPUT_PROXY.MP4"

Performance cible: >10x temps réel (hardware encoding Intel Iris Xe)
"""

import os
import subprocess
import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Callable
from dataclasses import dataclass
from enum import Enum
import threading
import queue


class ProxyStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ProxyJob:
    """Représente un job de transcodage proxy"""
    id: str
    input_path: str
    output_path: str
    status: ProxyStatus = ProxyStatus.PENDING
    progress_percent: float = 0.0
    fps: float = 0.0
    eta_seconds: Optional[int] = None
    error_message: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    input_duration_seconds: Optional[float] = None


class ProxyFactory:
    """
    Gestionnaire de transcodage de proxies.
    Utilise une queue et des workers pour paralléliser.
    """

    # Commande FFmpeg VAAPI optimisée pour proxies Premiere Pro
    # VAAPI (Video Acceleration API) - API Linux standard pour Intel GPU
    # Note: Avec -hwaccel_output_format vaapi, les frames sont déjà sur GPU
    FFMPEG_CMD_TEMPLATE = [
        "ffmpeg", "-y", "-hide_banner",
        "-init_hw_device", "vaapi=hw:/dev/dri/renderD128",
        "-hwaccel", "vaapi",
        "-hwaccel_output_format", "vaapi",
        "-i", "{input}",
        "-vf", "scale_vaapi=w=1280:h=720:format=nv12",
        "-c:v", "hevc_vaapi",
        "-profile:v", "main",
        "-g", "24",
        "-color_primaries", "bt2020",
        "-colorspace", "bt2020nc",
        "-color_trc", "unspecified",
        "-tag:v", "hvc1",
        "-c:a", "aac", "-b:a", "128k",
        "-progress", "pipe:1",
        "{output}"
    ]

    # Commande fallback si QSV non disponible (CPU)
    FFMPEG_CMD_FALLBACK = [
        "ffmpeg", "-y", "-hide_banner",
        "-i", "{input}",
        "-vf", "scale=1280:720",
        "-c:v", "libx265",
        "-preset", "fast",
        "-crf", "23",
        "-tag:v", "hvc1",
        "-c:a", "aac", "-b:a", "128k",
        "-progress", "pipe:1",
        "{output}"
    ]

    def __init__(
        self,
        output_dir: str,
        max_workers: int = 2,
        use_qsv: bool = True,
        progress_callback: Optional[Callable[[ProxyJob], None]] = None,
    ):
        """
        Args:
            output_dir: Dossier de destination des proxies
            max_workers: Nombre de jobs parallèles (2-3 recommandé)
            use_qsv: Utiliser Intel QSV (sinon CPU fallback)
            progress_callback: Fonction appelée à chaque mise à jour de progression
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.max_workers = max_workers
        self.use_qsv = use_qsv
        self.progress_callback = progress_callback

        self.jobs: Dict[str, ProxyJob] = {}
        self.job_queue: queue.Queue = queue.Queue()

        self._workers: List[threading.Thread] = []
        self._running = False

    def start(self):
        """Démarre les workers"""
        self._running = True
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker_loop, daemon=True)
            worker.start()
            self._workers.append(worker)

    def stop(self):
        """Arrête les workers"""
        self._running = False
        for _ in self._workers:
            self.job_queue.put(None)  # Signal d'arrêt

    def add_job(self, input_path: str, job_id: Optional[str] = None) -> ProxyJob:
        """
        Ajoute un job à la queue.

        Args:
            input_path: Chemin du fichier source
            job_id: ID optionnel (sinon généré)

        Returns:
            Le job créé
        """
        if job_id is None:
            job_id = f"proxy_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{len(self.jobs)}"

        input_file = Path(input_path)
        output_name = f"{input_file.stem}_PROXY.mp4"
        output_path = self.output_dir / output_name

        job = ProxyJob(
            id=job_id,
            input_path=str(input_file),
            output_path=str(output_path),
        )

        # Obtenir la durée du fichier source
        job.input_duration_seconds = self._get_duration(input_path)

        self.jobs[job_id] = job
        self.job_queue.put(job_id)

        return job

    def get_job(self, job_id: str) -> Optional[ProxyJob]:
        """Retourne un job par son ID"""
        return self.jobs.get(job_id)

    def get_all_jobs(self) -> List[ProxyJob]:
        """Retourne tous les jobs"""
        return list(self.jobs.values())

    def get_queue_status(self) -> Dict:
        """Retourne le statut de la queue"""
        status_counts = {s.value: 0 for s in ProxyStatus}
        for job in self.jobs.values():
            status_counts[job.status.value] += 1

        return {
            "queue_size": self.job_queue.qsize(),
            "total_jobs": len(self.jobs),
            "workers": self.max_workers,
            "use_qsv": self.use_qsv,
            "status_counts": status_counts,
        }

    def _worker_loop(self):
        """Boucle de travail d'un worker"""
        while self._running:
            try:
                job_id = self.job_queue.get(timeout=1.0)
                if job_id is None:
                    break

                self._process_job(job_id)

            except queue.Empty:
                continue

    def _process_job(self, job_id: str):
        """Traite un job de transcodage"""
        job = self.jobs.get(job_id)
        if not job:
            return

        job.status = ProxyStatus.RUNNING
        job.started_at = datetime.now().isoformat()
        self._notify_progress(job)

        try:
            # Construire la commande
            if self.use_qsv:
                cmd = [
                    arg.format(input=job.input_path, output=job.output_path)
                    for arg in self.FFMPEG_CMD_TEMPLATE
                ]
            else:
                cmd = [
                    arg.format(input=job.input_path, output=job.output_path)
                    for arg in self.FFMPEG_CMD_FALLBACK
                ]

            # Exécuter FFmpeg
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
            )

            # Parser la progression
            self._parse_ffmpeg_progress(process, job)

            # Attendre la fin
            returncode = process.wait()

            if returncode == 0:
                job.status = ProxyStatus.COMPLETED
                job.progress_percent = 100.0
            else:
                job.status = ProxyStatus.FAILED
                stderr = process.stderr.read() if process.stderr else ""
                job.error_message = stderr[:500]  # Limiter la taille

        except Exception as e:
            job.status = ProxyStatus.FAILED
            job.error_message = str(e)

        job.completed_at = datetime.now().isoformat()
        self._notify_progress(job)

    def _parse_ffmpeg_progress(self, process: subprocess.Popen, job: ProxyJob):
        """Parse la sortie de progression FFmpeg"""
        current_time_us = 0

        for line in process.stdout:
            if not self._running:
                process.terminate()
                job.status = ProxyStatus.CANCELLED
                return

            line = line.strip()

            # Format: key=value
            if "=" in line:
                key, value = line.split("=", 1)

                if key == "out_time_us":
                    try:
                        current_time_us = int(value)
                        if job.input_duration_seconds:
                            progress = (current_time_us / 1_000_000) / job.input_duration_seconds
                            job.progress_percent = min(progress * 100, 99.9)
                    except:
                        pass

                elif key == "fps":
                    try:
                        job.fps = float(value)
                    except:
                        pass

                elif key == "speed":
                    try:
                        # speed=15.2x
                        speed = float(value.rstrip("x"))
                        if job.input_duration_seconds and speed > 0:
                            remaining = job.input_duration_seconds * (1 - job.progress_percent / 100)
                            job.eta_seconds = int(remaining / speed)
                    except:
                        pass

            # Notifier régulièrement
            if job.progress_percent % 5 < 0.5:  # Environ toutes les 5%
                self._notify_progress(job)

    def _get_duration(self, input_path: str) -> Optional[float]:
        """Obtient la durée d'un fichier via ffprobe"""
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "json",
                    input_path
                ],
                capture_output=True,
                text=True,
            )
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
        except:
            return None

    def _notify_progress(self, job: ProxyJob):
        """Notifie la progression via le callback"""
        if self.progress_callback:
            self.progress_callback(job)


# Fonction utilitaire pour usage simple
def create_proxy(
    input_path: str,
    output_dir: str,
    use_qsv: bool = True,
) -> Dict:
    """
    Crée un proxy pour un fichier unique (synchrone).

    Args:
        input_path: Fichier source
        output_dir: Dossier de destination
        use_qsv: Utiliser Intel QSV

    Returns:
        Résultat du transcodage
    """
    factory = ProxyFactory(output_dir, max_workers=1, use_qsv=use_qsv)
    job = factory.add_job(input_path)

    # Exécuter directement sans threads
    factory._process_job(job.id)

    return {
        "job_id": job.id,
        "status": job.status.value,
        "input_path": job.input_path,
        "output_path": job.output_path,
        "error": job.error_message,
    }


def check_qsv_available() -> bool:
    """Vérifie si Intel VAAPI est disponible (anciennement QSV)"""
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-hide_banner",
                "-init_hw_device", "vaapi=hw:/dev/dri/renderD128",
                "-f", "lavfi", "-i", "nullsrc",
                "-vf", "format=nv12,hwupload",
                "-c:v", "hevc_vaapi",
                "-t", "0.1", "-f", "null", "-"
            ],
            capture_output=True,
            timeout=10,
        )
        return result.returncode == 0
    except:
        return False


def check_vaapi_available() -> bool:
    """Vérifie si Intel VAAPI est disponible"""
    return check_qsv_available()  # Alias pour compatibilité
