"""
Module de scan des transferts en cours - O-GMIT v10.19

Scanne périodiquement les dossiers de destination des jobs RUNNING
pour calculer transferred_files et transferred_size en temps réel.

Ce module utilise un thread de fond qui met à jour un cache partagé.
Le cache est ensuite utilisé par /api/state pour enrichir les jobs.
"""

import os
import threading
import time
import logging
from typing import Dict, Any, Optional

import paths  # v12.1: Module de gestion des chemins

logger = logging.getLogger(__name__)

# Import lazy pour éviter les imports circulaires
_state_module = None
_constants_module = None


def _get_state():
    """Import lazy du module state."""
    global _state_module
    if _state_module is None:
        import state as s
        _state_module = s
    return _state_module


def _get_constants():
    """Import lazy des constantes."""
    global _constants_module
    if _constants_module is None:
        try:
            from constants import TRANSFER_SCAN_INTERVAL, IGNORED_DIRS, IGNORED_FILES, IGNORED_PREFIXES
            _constants_module = {
                'interval': TRANSFER_SCAN_INTERVAL,
                'ignored_dirs': IGNORED_DIRS,
                'ignored_files': IGNORED_FILES,
                'ignored_prefixes': IGNORED_PREFIXES
            }
        except ImportError:
            _constants_module = {
                'interval': 10,
                'ignored_dirs': {".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information"},
                'ignored_files': {".DS_Store", ".localized", "Thumbs.db", "desktop.ini"},
                'ignored_prefixes': {".", "._"}
            }
    return _constants_module


# Cache des progressions (job_id -> {transferred_files, transferred_size, scanned_at})
_transfer_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = threading.Lock()

# Configuration
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")

# Thread de scan
_scanner_thread: Optional[threading.Thread] = None
_scanner_running = False


def _should_ignore_file(filename: str) -> bool:
    """Vérifie si un fichier doit être ignoré."""
    constants = _get_constants()

    if filename in constants['ignored_files']:
        return True

    for prefix in constants['ignored_prefixes']:
        if filename.startswith(prefix):
            return True

    return False


def _scan_destination(dest_path: str) -> Dict[str, Any]:
    """
    Scanne un dossier de destination et compte les fichiers/taille.

    Args:
        dest_path: Chemin (ex: /nas/PROJECT/RUSHES/... ou /app/mnt_data/PROJECT/RUSHES/...)

    Returns:
        {transferred_files: int, transferred_size: int, error: str|None}
    """
    if not dest_path:
        return {"transferred_files": 0, "transferred_size": 0, "error": "Chemin invalide"}

    # v12.1: Utiliser paths.py pour convertir le chemin (supporte /nas/ et /app/mnt_data/)
    real_path = paths.to_storage_path(dest_path)

    if not real_path:
        return {"transferred_files": 0, "transferred_size": 0, "error": "Chemin invalide"}

    if not os.path.exists(real_path):
        return {"transferred_files": 0, "transferred_size": 0, "error": "Dossier inexistant"}

    constants = _get_constants()
    transferred_files = 0
    transferred_size = 0

    try:
        for root, dirs, files in os.walk(real_path):
            # Exclure les dossiers système
            dirs[:] = [d for d in dirs if d not in constants['ignored_dirs']]

            for fname in files:
                # Exclure les fichiers système
                if _should_ignore_file(fname):
                    continue

                try:
                    full_path = os.path.join(root, fname)
                    transferred_files += 1
                    transferred_size += os.path.getsize(full_path)
                except (OSError, IOError):
                    # Fichier inaccessible, on l'ignore
                    pass

        return {
            "transferred_files": transferred_files,
            "transferred_size": transferred_size,
            "error": None
        }
    except Exception as e:
        logger.warning(f"Erreur scan {real_path}: {e}")
        return {"transferred_files": 0, "transferred_size": 0, "error": str(e)}


def _scanner_loop():
    """Boucle principale du thread de scan."""
    global _scanner_running

    constants = _get_constants()
    interval = constants['interval']

    logger.info(f"🔍 Démarrage du scanner de transferts (intervalle: {interval}s)")

    while _scanner_running:
        try:
            state_module = _get_state()
            full_state = state_module.get_full_state()
            all_jobs = full_state.get("jobs", [])

            # Filtrer les jobs en cours de transfert OU en pause
            # v11.1.1: Ajout PAUSED et PAUSING pour afficher la taille transférée
            running_jobs = [
                j for j in all_jobs
                if j.get("status") in ("RUNNING", "RESUMING", "VERIFYING_SERVER", "PAUSED", "PAUSING")
                and not j.get("_pwa_upload")  # PWA gère son propre comptage
            ]

            if running_jobs:
                logger.debug(f"Scanner: {len(running_jobs)} job(s) en cours à analyser")

            with _cache_lock:
                # Nettoyer les entrées pour les jobs qui ne sont plus en cours
                running_ids = {j.get("id") for j in running_jobs}
                to_remove = [jid for jid in _transfer_cache if jid not in running_ids]
                for jid in to_remove:
                    del _transfer_cache[jid]

                # Scanner chaque job en cours
                for job in running_jobs:
                    job_id = job.get("id")
                    dest_path = job.get("final_path") or job.get("destination_path")

                    if not dest_path:
                        continue

                    scan_result = _scan_destination(dest_path)
                    scan_result["scanned_at"] = time.time()

                    _transfer_cache[job_id] = scan_result

                    if scan_result["transferred_files"] > 0:
                        logger.debug(f"Scanner [{job_id[:20]}]: {scan_result['transferred_files']} fichiers, "
                                   f"{scan_result['transferred_size'] / 1e9:.2f} Go")

        except Exception as e:
            logger.error(f"Erreur dans scanner_loop: {e}", exc_info=True)

        # Attendre avant le prochain scan
        time.sleep(interval)

    logger.info("🛑 Scanner de transferts arrêté")


def start_scanner():
    """Démarre le thread de scan si pas déjà en cours."""
    global _scanner_thread, _scanner_running

    if _scanner_running:
        return

    _scanner_running = True
    _scanner_thread = threading.Thread(target=_scanner_loop, daemon=True, name="TransferScanner")
    _scanner_thread.start()


def stop_scanner():
    """Arrête le thread de scan."""
    global _scanner_running
    _scanner_running = False


def get_transfer_progress(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Récupère la progression scannée pour un job.

    Args:
        job_id: ID du job

    Returns:
        {transferred_files: int, transferred_size: int, scanned_at: float} ou None
    """
    with _cache_lock:
        return _transfer_cache.get(job_id)


def get_all_transfer_progress() -> Dict[str, Dict[str, Any]]:
    """Récupère toutes les progressions scannées."""
    with _cache_lock:
        return dict(_transfer_cache)


# Démarrer le scanner automatiquement au chargement du module
start_scanner()
