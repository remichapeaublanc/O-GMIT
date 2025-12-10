"""
O-GMIT Prep Worker - Proxy Generator avec Déduplication
=========================================================
Worker dédié à la génération des proxies vidéo avec support:
- Copie de proxy pour les doublons (au lieu de régénération)
- Vérification de l'existence du proxy original avant copie
- File d'attente avec priorité
- Mode pause/resume

Architecture:
- prep-api    : Gère la BDD et expose les endpoints
- prep-worker : Consomme les jobs de proxy (ce fichier)
- prep-dash   : Interface utilisateur

# =============================================================================
# MIGRATION VERS SERVEUR DE PRODUCTION (Orico CF56 Pro)
# =============================================================================
# Ce code est actuellement configuré pour le NAS de DÉVELOPPEMENT (Synology DS1621+)
# qui n'a PAS de GPU Intel avec Quick Sync Video (QSV).
#
# SERVEUR DE PRODUCTION: Orico CF56 Pro
# - CPU: Intel Core i5-1240P (12 Cores: 4P + 8E)
# - iGPU: Intel Iris Xe 96EU Gen12 avec QSV (Quick Sync Video)
# - Capacité QSV: HEVC 10-bit hardware encoding/decoding
#
# LORS DE LA MIGRATION, MODIFIER LA FONCTION generate_proxy() AVEC:
#
# 1. Activer l'accélération matérielle QSV:
#    cmd = [
#        "ffmpeg", "-y", "-hide_banner",
#        "-init_hw_device", "qsv=hw:/dev/dri/renderD128",
#        "-filter_hw_device", "hw",
#        "-hwaccel", "qsv",
#        "-hwaccel_output_format", "qsv",
#        "-i", source_path,
#        ...
#    ]
#
# 2. Utiliser le codec HEVC QSV au lieu de libx264:
#    "-vf", "vpp_qsv=w=1280:h=720:format=p010le",  # Scaling GPU
#    "-c:v", "hevc_qsv",        # Codec HEVC hardware
#    "-profile:v", "main10",    # 10-bit pour S-Log3
#    "-low_power", "1",         # Mode basse consommation
#    "-preset", "veryfast",
#    "-global_quality", "25",   # CQP 25 (visuellement lossless)
#    "-look_ahead", "0",
#    "-g", "24",
#
# 3. Préserver les métadonnées couleur S-Log3:
#    "-color_primaries", "bt2020",
#    "-colorspace", "bt2020nc",
#    "-color_trc", "unspecified",  # Passthrough profil Log
#    "-tag:v", "hvc1",             # Compatibilité Apple/QuickTime
#
# 4. AUDIO CRITIQUE - Copier tous les canaux (compatibilité Premiere Pro):
#    "-map", "0:a", "-c:a", "copy",
#    # NE JAMAIS utiliser "-c:a aac" qui mixe en stéréo !
#    # La correspondance des canaux audio est la CAUSE #1 d'échec
#    # de liaison des proxies dans Premiere Pro.
#
# PERFORMANCE ATTENDUE SUR ORICO CF56 PRO:
# - ~15x temps réel (1h de rush = ~4 min de transcodage)
# - 2-3 jobs parallèles grâce au dual MFX engine
# - CPU libéré pour autres tâches (le GPU fait le travail)
#
# DOCUMENTATION DE RÉFÉRENCE:
# - docs/specs/SPECS_PROXY_PREMIERE_PRO.md
# - docs/architecture/ARCHITECTURE_MATERIELLE_ORICO_DIT_STATION.md
# - docs/architecture/ARCHITECTURE_BRIQUE_2_RUSHES_PREPARATION.md (section 8)
# =============================================================================

v2.0 - 2025-12-08
- Ajout copie proxy pour doublons (déduplication)
- Support API v2 avec deep_hash
- Gestion mode pause/resume
"""

import os
import sys
import time
import logging
import subprocess
import shutil
import signal
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, Tuple, List, Dict, Any

import requests
import yaml

# =============================================================================
# Variables globales pour contrôle FFmpeg
# =============================================================================
_current_ffmpeg_process: Optional[subprocess.Popen] = None
_current_output_path: Optional[str] = None
_current_task_id: Optional[str] = None
_task_killed: bool = False  # Flag pour arrêter la boucle de fichiers

# Configuration logging
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("prep-worker")

# =============================================================================
# Configuration
# =============================================================================

PREP_API_URL = os.environ.get("PREP_API_URL", "http://ogmit-prep-api:9002")
NAS_ROOT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
CONFIG_DIR = os.environ.get("CONFIG_DIR", "/app/config")
POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "5"))  # secondes
MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT", "1"))  # proxies simultanés


@dataclass
class ProxyConfig:
    """
    Configuration pour la génération des proxies.

    # =========================================================================
    # CONFIGURATION DÉVELOPPEMENT (Synology DS1621+)
    # =========================================================================
    # Cette configuration utilise libx264 (encodage CPU software) car le
    # Synology DS1621+ n'a pas de GPU Intel avec QSV.
    #
    # PROBLÈMES CONNUS AVEC CETTE CONFIG:
    # - Encodage lent (CPU AMD Ryzen, pas optimisé pour transcodage)
    # - Charge CPU à 100% pendant de longues heures
    #
    # =========================================================================
    # CONFIGURATION PRODUCTION (Orico CF56 Pro) - À UTILISER EN PROD
    # =========================================================================
    # resolution: str = "1280x720"
    # quality: int = 25              # global_quality pour QSV
    # codec: str = "hevc_qsv"        # Codec hardware Intel
    # hwaccel: str = "qsv"           # Quick Sync Video
    # container: str = "mov"
    # suffix: str = "_Proxy"
    # audio_codec: str = "copy"      # CRITIQUE: copier tous les canaux
    # audio_bitrate: str = ""        # Non utilisé avec copy
    # =========================================================================
    """
    resolution: str = "1280x720"
    quality: int = 23
    codec: str = "libx264"
    hwaccel: str = "none"
    container: str = "mov"
    suffix: str = "_Proxy"
    audio_codec: str = "copy"  # IMPORTANT: copier tous les canaux audio
    audio_bitrate: str = "128k"


def load_proxy_config() -> ProxyConfig:
    """Charge la configuration depuis settings.yaml."""
    config_path = os.path.join(CONFIG_DIR, "settings.yaml")

    if os.path.exists(config_path):
        try:
            with open(config_path, "r") as f:
                settings = yaml.safe_load(f) or {}

            proxy_settings = settings.get("prep", {}).get("proxy", {})

            return ProxyConfig(
                resolution=proxy_settings.get("resolution", "1280x720"),
                quality=proxy_settings.get("quality", 23),
                codec=proxy_settings.get("codec", "libx264"),
                hwaccel=proxy_settings.get("hwaccel", "none"),
                container=proxy_settings.get("container", "mov"),
                suffix=proxy_settings.get("suffix", "_Proxy"),
                audio_codec=proxy_settings.get("audio_codec", "copy"),
                audio_bitrate=proxy_settings.get("audio_bitrate", "128k"),
            )
        except Exception as e:
            logger.warning(f"Erreur lecture config: {e}, utilisation défauts")

    return ProxyConfig()


# =============================================================================
# API Client
# =============================================================================

class PrepAPIClient:
    """Client pour communiquer avec prep-api."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def health_check(self) -> bool:
        """Vérifie que l'API est accessible."""
        try:
            resp = self.session.get(f"{self.base_url}/health", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def get_proxy_queue(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Récupère les rushes en attente de proxy."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/proxy/queue",
                params={"limit": limit},
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("queue", [])
        except Exception as e:
            logger.error(f"Erreur get_proxy_queue: {e}")
        return []

    def get_rush_info(self, rush_id: str) -> Optional[Dict[str, Any]]:
        """Récupère les infos d'un rush."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/rushes/{rush_id}",
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.error(f"Erreur get_rush_info: {e}")
        return None

    def get_proxy_for_hash(self, deep_hash: str) -> Optional[Dict[str, Any]]:
        """Récupère le proxy existant pour un hash (si existe)."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/proxy/by-hash/{deep_hash}",
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.debug(f"Pas de proxy existant pour hash: {e}")
        return None

    def update_rush_proxy_status(
        self,
        rush_id: str,
        status: str,
        proxy_id: Optional[str] = None,
        error: Optional[str] = None
    ) -> bool:
        """Met à jour le statut proxy d'un rush."""
        try:
            data = {"proxy_status": status}
            if proxy_id:
                data["proxy_id"] = proxy_id
            if error:
                data["proxy_error"] = error

            resp = self.session.patch(
                f"{self.base_url}/api/v2/worker/rushes/{rush_id}/proxy",
                json=data,
                timeout=10
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Erreur update_rush_proxy_status: {e}")
        return False

    def create_proxy_entry(
        self,
        rush_id: str,
        proxy_path: str,
        proxy_size: int,
        generation_type: str,
        copied_from_proxy_id: Optional[str] = None,
        generation_duration_ms: Optional[int] = None
    ) -> Optional[str]:
        """Crée une entrée proxy dans la BDD."""
        try:
            resp = self.session.post(
                f"{self.base_url}/api/v2/worker/proxies",
                json={
                    "rush_id": rush_id,
                    "proxy_path": proxy_path,
                    "proxy_size": proxy_size,
                    "generation_type": generation_type,
                    "copied_from_proxy_id": copied_from_proxy_id,
                    "generation_duration_ms": generation_duration_ms,
                },
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json().get("proxy_id")
        except Exception as e:
            logger.error(f"Erreur create_proxy_entry: {e}")
        return None

    def check_task_completion(self, task_id: str) -> bool:
        """Vérifie et met à jour le statut de la tâche si complète."""
        try:
            resp = self.session.post(
                f"{self.base_url}/api/v2/worker/tasks/{task_id}/check-completion",
                timeout=10
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Erreur check_task_completion: {e}")
        return False

    def is_queue_paused(self) -> bool:
        """Vérifie si la queue est en pause."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/queue/status",
                timeout=5
            )
            if resp.status_code == 200:
                return resp.json().get("paused", False)
        except Exception:
            pass
        return False

    def send_heartbeat(self, current_file: Optional[str] = None) -> Tuple[bool, bool]:
        """
        Envoie un heartbeat à l'API pour signaler que le worker est actif.

        Returns:
            Tuple[bool, bool]: (success, stop_requested)
        """
        try:
            params = {}
            if current_file:
                params["current_file"] = current_file
            resp = self.session.post(
                f"{self.base_url}/api/v2/worker/heartbeat",
                params=params,
                timeout=5
            )
            if resp.status_code == 200:
                data = resp.json()
                stop_requested = data.get("stop_requested", False)
                return True, stop_requested
            return False, False
        except Exception:
            return False, False

    def get_task_worker_command(self, task_id: str) -> Optional[str]:
        """
        Récupère la commande worker en attente pour une tâche.

        Returns:
            Commande (PAUSE, RESUME, KILL) ou None
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/tasks/{task_id}/worker-command",
                timeout=5
            )
            if resp.status_code == 200:
                return resp.json().get("command")
        except Exception:
            pass
        return None

    def clear_task_worker_command(self, task_id: str) -> bool:
        """Efface la commande worker après exécution."""
        try:
            resp = self.session.delete(
                f"{self.base_url}/api/v2/tasks/{task_id}/worker-command",
                timeout=5
            )
            return resp.status_code == 200
        except Exception:
            return False

    def update_task_status(self, task_id: str, status: str, error_message: Optional[str] = None) -> bool:
        """Met à jour le statut d'une tâche."""
        try:
            data = {"status": status}
            if error_message:
                data["error_message"] = error_message
            resp = self.session.patch(
                f"{self.base_url}/api/v2/tasks/{task_id}/status",
                json=data,
                timeout=5
            )
            return resp.status_code == 200
        except Exception:
            return False


# =============================================================================
# Proxy Generator
# =============================================================================

def get_proxy_output_path(
    source_path: str,
    nas_root: str,
    config: ProxyConfig
) -> str:
    """
    Calcule le chemin de sortie du proxy.

    Transformation: RUSHES -> PROXIES en conservant toute la structure.

    Exemple:
        source: /app/mnt_data/PROJECT/RUSHES/2025-12-06/TOM/task/file.MP4
        proxy:  /app/mnt_data/PROJECT/PROXIES/2025-12-06/TOM/task/file_Proxy.mov
    """
    source = Path(source_path)
    parts = list(source.parts)

    # Chercher "RUSHES" dans le chemin (insensible à la casse)
    rushes_idx = None
    for i, part in enumerate(parts):
        if part.upper() == "RUSHES":
            rushes_idx = i
            break

    if rushes_idx is not None:
        parts[rushes_idx] = "PROXIES"
        proxy_dir = Path(*parts[:-1])
    else:
        proxy_dir = Path(nas_root) / "PROXIES"

    stem = source.stem
    new_name = f"{stem}{config.suffix}.{config.container}"

    return str(proxy_dir / new_name)


def generate_proxy(
    source_path: str,
    output_path: str,
    config: ProxyConfig,
    api: Optional['PrepAPIClient'] = None,
    task_id: Optional[str] = None
) -> Tuple[bool, Optional[str], Optional[int]]:
    """
    Génère un proxy avec FFmpeg.

    Supporte les commandes:
    - PAUSE: SIGSTOP pour geler FFmpeg (reprise possible)
    - RESUME: SIGCONT pour reprendre
    - KILL: SIGTERM pour arrêter la tâche

    # =========================================================================
    # VERSION DÉVELOPPEMENT - SYNOLOGY DS1621+ (CPU AMD Ryzen)
    # =========================================================================

    Returns:
        (success, error_message, duration_ms)
    """
    global _current_ffmpeg_process, _current_output_path, _current_task_id, _task_killed

    if not os.path.exists(source_path):
        return False, f"Source non trouvée: {source_path}", None

    # Créer le dossier de destination
    output_dir = os.path.dirname(output_path)
    os.makedirs(output_dir, exist_ok=True)

    start_time = time.time()

    # Commande FFmpeg optimisée pour dev (Synology)
    cmd = [
        "ffmpeg",
        "-y",                      # Écraser si existe
        "-threads", "4",           # Limite threads (réduit charge CPU)
        "-i", source_path,
        # Vidéo
        "-c:v", "libx264",
        "-preset", "ultrafast",    # Le plus rapide pour dev
        "-tune", "fastdecode",     # Optimise lecture NLE
        "-crf", "26",              # Qualité acceptable pour proxies
        "-profile:v", "main",      # Profil universel
        "-level", "4.0",           # Compatibilité large
        "-vf", "scale=-2:540",     # Hauteur 540p, largeur auto (ratio préservé)
        "-g", "30",                # GOP court (meilleur scrubbing)
        "-bf", "2",                # B-frames
        "-pix_fmt", "yuv420p",     # CRITIQUE: compatibilité QuickTime/Premiere
        # Audio - COPIER tous les canaux (requis pour Premiere Pro)
        "-c:a", "copy",
        "-map", "0",               # Tous les flux (vidéo + audio multi-canal)
        "-map_metadata", "0",      # Préserve métadonnées
        # Conteneur MOV optimisé
        "-movflags", "+faststart+write_colr",
        output_path
    ]

    logger.info(f"FFmpeg: {os.path.basename(source_path)} -> {os.path.basename(output_path)}")
    logger.debug(f"Commande: {' '.join(cmd)}")

    try:
        # Utiliser Popen pour pouvoir contrôler le process
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Stocker dans les variables globales pour contrôle externe
        _current_ffmpeg_process = process
        _current_output_path = output_path
        _current_task_id = task_id

        # Vérifier les commandes toutes les 0.5s
        CHECK_INTERVAL = 0.5
        is_paused = False

        while True:
            # Vérifier si le process est terminé (non-bloquant)
            return_code = process.poll()

            if return_code is not None:
                # Process terminé
                break

            # Vérifier si une commande est en attente
            if api and task_id:
                try:
                    command = api.get_task_worker_command(task_id)
                    if command:
                        api.clear_task_worker_command(task_id)

                        if command == "PAUSE" and not is_paused:
                            logger.info(f"SIGSTOP envoyé à FFmpeg (pid={process.pid})")
                            process.send_signal(signal.SIGSTOP)
                            is_paused = True
                            api.update_task_status(task_id, "PAUSED_MID_TRANSCODE")

                        elif command == "RESUME" and is_paused:
                            logger.info(f"SIGCONT envoyé à FFmpeg (pid={process.pid})")
                            process.send_signal(signal.SIGCONT)
                            is_paused = False
                            api.update_task_status(task_id, "PROXYING")

                        elif command == "KILL":
                            logger.warning("KILL demandé - arrêt de FFmpeg et de la tâche")
                            process.terminate()
                            try:
                                process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                process.kill()
                            # Nettoyer le fichier partiel
                            if os.path.exists(output_path):
                                os.remove(output_path)
                                logger.info(f"Fichier partiel supprimé: {output_path}")
                            # Marquer la tâche comme killed pour arrêter la boucle
                            _task_killed = True
                            _current_ffmpeg_process = None
                            return False, "KILLED_BY_USER", None

                except Exception as e:
                    logger.debug(f"Erreur vérification commande: {e}")

            time.sleep(CHECK_INTERVAL)

            # Timeout global de 2 heures (augmenté car pause possible)
            now = time.time()
            if not is_paused and (now - start_time) > 7200:
                process.kill()
                _current_ffmpeg_process = None
                return False, "Timeout FFmpeg (2h)", None

        # Nettoyer les variables globales
        _current_ffmpeg_process = None
        _current_output_path = None

        duration_ms = int((time.time() - start_time) * 1000)

        if return_code == 0:
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                logger.info(f"Proxy créé: {output_path} ({duration_ms}ms)")
                return True, None, duration_ms
            else:
                return False, "Fichier de sortie vide ou absent", duration_ms
        else:
            return False, f"FFmpeg erreur (code {return_code})", duration_ms

    except subprocess.TimeoutExpired:
        _current_ffmpeg_process = None
        return False, "Timeout FFmpeg", None
    except Exception as e:
        _current_ffmpeg_process = None
        return False, str(e), None


def copy_proxy(
    source_proxy_path: str,
    target_proxy_path: str
) -> Tuple[bool, Optional[str], Optional[int]]:
    """
    Copie un proxy existant pour un fichier doublon.

    Cette fonction est utilisée quand un fichier est identifié comme doublon
    (même deep_hash qu'un fichier existant) et qu'un proxy existe déjà.
    Au lieu de régénérer le proxy (coûteux en CPU), on le copie simplement.

    Returns:
        (success, error_message, duration_ms)
    """
    # Transformer le chemin API en chemin worker
    source_path = transform_path_for_worker(source_proxy_path)

    if not os.path.exists(source_path):
        return False, f"Proxy source non trouvé: {source_path}", None

    # Créer le dossier de destination
    target_dir = os.path.dirname(target_proxy_path)
    os.makedirs(target_dir, exist_ok=True)

    start_time = time.time()

    try:
        shutil.copy2(source_path, target_proxy_path)
        duration_ms = int((time.time() - start_time) * 1000)

        if os.path.exists(target_proxy_path):
            logger.info(f"Proxy copié: {os.path.basename(target_proxy_path)} ({duration_ms}ms)")
            return True, None, duration_ms
        else:
            return False, "Fichier copié introuvable", duration_ms

    except Exception as e:
        return False, f"Erreur copie: {e}", None


def transform_path_for_worker(path: str) -> str:
    """
    Transforme un chemin de l'API vers le montage du worker.

    L'API utilise /nas/ comme préfixe (hérité de Brique 1)
    Le worker utilise /app/mnt_data/ comme point de montage
    """
    NAS_MOUNT_API = "/nas/"
    NAS_MOUNT_WORKER = NAS_ROOT + "/"

    if path.startswith(NAS_MOUNT_API):
        return path.replace(NAS_MOUNT_API, NAS_MOUNT_WORKER, 1)
    return path


# =============================================================================
# Process Rush
# =============================================================================

def process_rush(
    api: PrepAPIClient,
    rush: Dict[str, Any],
    config: ProxyConfig
) -> Tuple[bool, bool]:
    """
    Traite un rush: génère ou copie son proxy.

    Logique de déduplication:
    1. Si is_duplicate ET proxy original existe -> COPIER le proxy
    2. Sinon -> GÉNÉRER le proxy

    Returns:
        Tuple[bool, bool]: (success, task_killed)
        - success: True si proxy généré/copié avec succès
        - task_killed: True si la tâche a été killed (arrêter le traitement)
    """
    global _task_killed
    _task_killed = False  # Réinitialiser le flag

    rush_id = rush["id"]
    task_id = rush["task_id"]
    filename = rush["filename"]
    deep_hash = rush["deep_hash"]
    is_duplicate = rush.get("is_duplicate", False)

    logger.info(f"Traitement: {filename} (duplicate={is_duplicate})")

    # Marquer comme en cours
    api.update_rush_proxy_status(rush_id, "PROCESSING")

    # Calculer le chemin de sortie
    source_path = transform_path_for_worker(rush["source_path"])
    output_path = get_proxy_output_path(source_path, NAS_ROOT, config)

    # Si doublon, vérifier si le proxy original existe
    if is_duplicate:
        existing_proxy = api.get_proxy_for_hash(deep_hash)
        if existing_proxy and existing_proxy.get("proxy_path"):
            # Copier le proxy existant
            success, error, duration_ms = copy_proxy(
                existing_proxy["proxy_path"],
                output_path
            )

            if success:
                proxy_size = os.path.getsize(output_path)
                proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

                proxy_id = api.create_proxy_entry(
                    rush_id=rush_id,
                    proxy_path=proxy_path_for_api,
                    proxy_size=proxy_size,
                    generation_type="copied",
                    copied_from_proxy_id=existing_proxy.get("id"),
                    generation_duration_ms=duration_ms,
                )

                api.update_rush_proxy_status(rush_id, "COPIED", proxy_id=proxy_id)
                logger.info(f"OK COPIÉ: {filename}")
                api.check_task_completion(task_id)
                return True, False
            else:
                logger.warning(f"Copie échouée pour {filename}: {error}")
                # Fallback: générer le proxy

    # Générer le proxy (avec support pause/resume/kill)
    success, error, duration_ms = generate_proxy(
        source_path, output_path, config, api=api, task_id=task_id
    )

    if success:
        proxy_size = os.path.getsize(output_path)
        proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

        proxy_id = api.create_proxy_entry(
            rush_id=rush_id,
            proxy_path=proxy_path_for_api,
            proxy_size=proxy_size,
            generation_type="generated",
            generation_duration_ms=duration_ms,
        )

        api.update_rush_proxy_status(rush_id, "SUCCESS", proxy_id=proxy_id)
        logger.info(f"OK GÉNÉRÉ: {filename}")
        # Vérifier si la tâche est complète
        api.check_task_completion(task_id)
        return True, False

    elif error == "KILLED_BY_USER":
        # Tâche tuée - mettre la tâche en erreur et arrêter
        api.update_rush_proxy_status(rush_id, "ERROR", error="Arrêté par l'utilisateur")
        api.update_task_status(task_id, "ERROR", "Arrêté par l'utilisateur")
        logger.info(f"TÂCHE TUÉE: {filename} - arrêt du traitement")
        return False, True  # task_killed = True

    else:
        api.update_rush_proxy_status(rush_id, "ERROR", error=error)
        logger.error(f"ERREUR {filename}: {error}")
        # Vérifier si la tâche est complète (même avec erreur)
        api.check_task_completion(task_id)
        return False, False


# =============================================================================
# Worker Loop
# =============================================================================

def worker_loop():
    """Boucle principale du worker."""
    logger.info("=" * 60)
    logger.info("O-GMIT Prep Worker v2 démarré")
    logger.info(f"API: {PREP_API_URL}")
    logger.info(f"NAS: {NAS_ROOT}")
    logger.info(f"Poll interval: {POLL_INTERVAL}s")
    logger.info("=" * 60)

    api = PrepAPIClient(PREP_API_URL)
    config = load_proxy_config()

    logger.info(f"Config proxy: {config.resolution}, codec={config.codec}, quality={config.quality}")

    # Attendre que l'API soit prête
    retry_count = 0
    while not api.health_check():
        retry_count += 1
        logger.warning(f"API non disponible, retry {retry_count}...")
        time.sleep(5)
        if retry_count > 60:
            logger.error("API non disponible après 5 minutes, arrêt")
            sys.exit(1)

    logger.info("API connectée")

    # Boucle principale
    current_file = None
    paused_logged = False  # Pour éviter de spammer les logs
    while True:
        try:
            # Envoyer un heartbeat à l'API et vérifier si arrêt demandé
            # Note: current_file est None sauf pendant le traitement d'un rush
            hb_success, stop_requested = api.send_heartbeat(current_file)

            # Réinitialiser current_file après le heartbeat
            # Il sera redéfini juste avant process_rush() si on traite un fichier
            current_file = None

            # Mode pause forcée : le worker reste actif mais n'encode pas
            if stop_requested:
                if not paused_logged:
                    logger.info("Worker en pause forcée - en attente de reprise...")
                    paused_logged = True
                current_file = None
                time.sleep(POLL_INTERVAL)
                continue
            else:
                if paused_logged:
                    logger.info("Reprise du worker - sortie du mode pause")
                    paused_logged = False

            # Vérifier si la queue est en pause
            if api.is_queue_paused():
                logger.debug("Queue en pause, attente...")
                current_file = None
                time.sleep(POLL_INTERVAL)
                continue

            # Récupérer les rushes en attente
            queue = api.get_proxy_queue(limit=MAX_CONCURRENT)

            if queue:
                logger.info(f"{len(queue)} rush(es) en attente")

                for rush in queue:
                    # Vérifier arrêt entre chaque rush
                    _, stop_requested = api.send_heartbeat(current_file)
                    if stop_requested:
                        logger.info("Pause demandée - arrêt entre les rushes")
                        break
                    current_file = rush.get("filename", "unknown")

                    # Traiter le rush (génération ou copie de proxy)
                    # Retourne (success, task_killed)
                    success, task_killed = process_rush(api, rush, config)

                    if task_killed:
                        # La tâche a été killed par l'utilisateur
                        # Arrêter le traitement de cette tâche et passer à la suivante
                        logger.info("Tâche killed - arrêt du traitement")
                        break

                current_file = None
            else:
                logger.debug("Aucun proxy en attente")
                current_file = None

            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Arrêt demandé (CTRL+C)")
            break
        except Exception as e:
            logger.error(f"Erreur worker: {e}")
            time.sleep(10)


if __name__ == "__main__":
    worker_loop()
