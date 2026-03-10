"""
Module de gestion des devices bloqués
O-GMIT v10.14 - Identification & Blocage

Ce module gère la liste des devices (fingerprint + IP) bloqués par l'admin.
Le blocage se fait sur fingerprint ET/OU IP locale.

Fichier de persistance: /app/data/blocked_devices.json
"""

import os
import json
import time
import threading
import logging
from typing import Dict, Any, Optional, List, Tuple

logger = logging.getLogger(__name__)


def makedirs_open(path: str, mode: int = 0o777) -> None:
    """Crée un dossier avec permissions ouvertes (777)."""
    if os.path.exists(path):
        try:
            os.chmod(path, mode)
        except Exception:
            pass
        return
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            try:
                os.chmod(dir_path, mode)
            except Exception:
                pass


# Configuration
BLOCKED_DEVICES_FILE = os.environ.get("BLOCKED_DEVICES_FILE", "/app/data/blocked_devices.json")

_blocked_lock = threading.Lock()


def _ensure_file_exists():
    """Crée le fichier s'il n'existe pas."""
    if not os.path.exists(BLOCKED_DEVICES_FILE):
        dir_path = os.path.dirname(BLOCKED_DEVICES_FILE)
        if dir_path and not os.path.exists(dir_path):
            makedirs_open(dir_path)
        with open(BLOCKED_DEVICES_FILE, 'w') as f:
            json.dump({"blocked": [], "history": []}, f, indent=2)


def _load_blocked_data() -> Dict[str, Any]:
    """Charge les données de blocage."""
    _ensure_file_exists()
    try:
        with open(BLOCKED_DEVICES_FILE, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {"blocked": [], "history": []}


def _save_blocked_data(data: Dict[str, Any]):
    """Sauvegarde les données de blocage."""
    _ensure_file_exists()
    try:
        with open(BLOCKED_DEVICES_FILE, 'w') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde blocked_devices: {e}")


def is_device_blocked(device_id: str = None, local_ip: str = None) -> Tuple[bool, Optional[Dict]]:
    """
    Vérifie si un device est bloqué (par fingerprint OU par IP).

    Args:
        device_id: Fingerprint du device (ex: "fp_a7b3c9d2")
        local_ip: IP locale du device (ex: "192.168.1.45")

    Returns:
        Tuple (is_blocked: bool, block_info: dict ou None)
    """
    if not device_id and not local_ip:
        return False, None

    with _blocked_lock:
        data = _load_blocked_data()

        for entry in data.get("blocked", []):
            # Vérifier par fingerprint
            if device_id and entry.get("device_id") == device_id:
                return True, entry
            # Vérifier par IP
            if local_ip and local_ip != "unknown" and entry.get("local_ip") == local_ip:
                return True, entry

        return False, None


def block_device(
    device_id: str,
    local_ip: str = None,
    blocked_by: str = "admin",
    job_id: str = None,
    token_name: str = None,
    reason: str = None
) -> Dict[str, Any]:
    """
    Bloque un device.

    Args:
        device_id: Fingerprint du device
        local_ip: IP locale (pour double blocage)
        blocked_by: Qui a bloqué (pour audit)
        job_id: ID du job qui a déclenché le blocage
        token_name: Nom du token utilisé par le device
        reason: Raison du blocage (v11.5.3)

    Returns:
        Entrée de blocage créée
    """
    with _blocked_lock:
        data = _load_blocked_data()

        # Vérifier si déjà bloqué
        for entry in data.get("blocked", []):
            if entry.get("device_id") == device_id:
                logger.info(f"⚠️ Device {device_id} déjà bloqué")
                return entry

        # Créer l'entrée de blocage
        # Ne pas stocker "unknown" comme IP (risque de bloquer tout le monde)
        effective_ip = local_ip if local_ip and local_ip != "unknown" else None

        block_entry = {
            "device_id": device_id,
            "local_ip": effective_ip,
            "token_name": token_name,
            "blocked_at": time.time(),
            "blocked_by": blocked_by,
            "trigger_job_id": job_id,
            "reason": reason or "Bloqué par l'administrateur"  # v11.5.3
        }

        data["blocked"].append(block_entry)

        # Ajouter à l'historique
        history_entry = {
            **block_entry,
            "action": "BLOCK"
        }
        data.setdefault("history", []).append(history_entry)

        _save_blocked_data(data)

        logger.warning(f"🚫 Device bloqué: {device_id} | IP: {local_ip} | Token: {token_name}")

        return block_entry


def unblock_device(device_id: str = None, local_ip: str = None, unblocked_by: str = "admin") -> bool:
    """
    Débloque un device par son fingerprint ou son IP.

    Args:
        device_id: Fingerprint du device à débloquer
        local_ip: IP du device à débloquer
        unblocked_by: Qui a débloqué

    Returns:
        True si un device a été débloqué
    """
    if not device_id and not local_ip:
        return False

    with _blocked_lock:
        data = _load_blocked_data()

        blocked = data.get("blocked", [])
        initial_count = len(blocked)

        # Filtrer pour retirer le device
        unblocked_entries = []
        new_blocked = []

        for entry in blocked:
            should_unblock = False
            if device_id and entry.get("device_id") == device_id:
                should_unblock = True
            if local_ip and entry.get("local_ip") == local_ip:
                should_unblock = True

            if should_unblock:
                unblocked_entries.append(entry)
            else:
                new_blocked.append(entry)

        data["blocked"] = new_blocked

        # Ajouter à l'historique
        for entry in unblocked_entries:
            history_entry = {
                **entry,
                "action": "UNBLOCK",
                "unblocked_at": time.time(),
                "unblocked_by": unblocked_by
            }
            data.setdefault("history", []).append(history_entry)
            logger.info(f"✅ Device débloqué: {entry.get('device_id')} | IP: {entry.get('local_ip')}")

        _save_blocked_data(data)

        return len(unblocked_entries) > 0


def get_all_blocked() -> List[Dict[str, Any]]:
    """Retourne la liste de tous les devices bloqués."""
    with _blocked_lock:
        data = _load_blocked_data()
        return data.get("blocked", [])


def get_block_history(limit: int = 50) -> List[Dict[str, Any]]:
    """Retourne l'historique des blocages/déblocages."""
    with _blocked_lock:
        data = _load_blocked_data()
        history = data.get("history", [])
        # Retourner les plus récents en premier
        return sorted(history, key=lambda x: x.get("blocked_at", 0), reverse=True)[:limit]


def clear_all_blocks() -> int:
    """
    Supprime tous les blocages (reset complet).
    Utile en cas de problème.

    Returns:
        Nombre de devices débloqués
    """
    with _blocked_lock:
        data = _load_blocked_data()
        count = len(data.get("blocked", []))

        # Ajouter tout à l'historique avant de vider
        for entry in data.get("blocked", []):
            history_entry = {
                **entry,
                "action": "CLEAR_ALL",
                "unblocked_at": time.time(),
                "unblocked_by": "admin_reset"
            }
            data.setdefault("history", []).append(history_entry)

        data["blocked"] = []
        _save_blocked_data(data)

        logger.warning(f"🔓 Reset complet: {count} devices débloqués")

        return count
