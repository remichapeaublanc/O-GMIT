"""
Module de stockage des manifests originaux - O-GMIT v12.1

Stocke les manifests de chaque upload/transfert pour :
- Traçabilité : savoir exactement ce qui était sur la carte source
- Re-vérification : pouvoir re-vérifier avec le manifest original
- Audit : preuve de ce qui a été transféré

Structure :
    /shared/data/manifests/
    ├── job_xxx_yyy.json   # Un fichier par job
    └── ...

Contenu de chaque fichier :
    {
        "job_id": "job_xxx",
        "source": "Agent Web" | "Agent macOS",
        "created_at": "2025-12-08T23:02:48",
        "total_files": 4,
        "total_size": 37795669540,
        "files": [
            {"path": "fichier.mp4", "size": 123456, "xxhash64": "abc123"},
            ...
        ]
    }
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List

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


# Dossier de stockage des manifests
MANIFESTS_DIR = os.environ.get("MANIFESTS_DIR", "/app/data/manifests")


def _ensure_manifests_dir():
    """Crée le dossier manifests s'il n'existe pas."""
    if not os.path.exists(MANIFESTS_DIR):
        makedirs_open(MANIFESTS_DIR)
        logger.info(f"📁 Dossier manifests créé: {MANIFESTS_DIR}")


def save_manifest(job_id: str, manifest: Dict[str, Any], source: str) -> bool:
    """
    Sauvegarde le manifest original d'un job.

    Args:
        job_id: ID du job
        manifest: Manifest avec la liste des fichiers (format: {"files": [...]})
        source: "Agent Web" ou "Agent macOS"

    Returns:
        True si sauvegarde réussie, False sinon
    """
    _ensure_manifests_dir()

    try:
        files_list = manifest.get("files", [])
        total_size = sum(f.get("size", 0) for f in files_list)

        manifest_data = {
            "job_id": job_id,
            "source": source,
            "created_at": datetime.now().isoformat(),
            "total_files": len(files_list),
            "total_size": total_size,
            "files": files_list,
            # Conserver les métadonnées supplémentaires si présentes
            "source_mountpoint": manifest.get("source_mountpoint"),
            "signature": manifest.get("signature"),
            "method": manifest.get("method")
        }

        filepath = os.path.join(MANIFESTS_DIR, f"{job_id}.json")

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(manifest_data, f, indent=2, ensure_ascii=False)

        logger.info(f"📋 Manifest sauvegardé: {job_id} ({len(files_list)} fichiers, {total_size / 1e9:.2f} Go)")
        return True

    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde manifest {job_id}: {e}")
        return False


def get_manifest(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Récupère le manifest original d'un job.

    Args:
        job_id: ID du job

    Returns:
        Le manifest complet ou None si non trouvé
    """
    filepath = os.path.join(MANIFESTS_DIR, f"{job_id}.json")

    if not os.path.exists(filepath):
        logger.warning(f"⚠️ Manifest non trouvé: {job_id}")
        return None

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"❌ Erreur lecture manifest {job_id}: {e}")
        return None


def get_manifest_files(job_id: str) -> Optional[List[Dict[str, Any]]]:
    """
    Récupère uniquement la liste des fichiers d'un manifest.

    Args:
        job_id: ID du job

    Returns:
        Liste des fichiers ou None si non trouvé
    """
    manifest = get_manifest(job_id)
    if manifest:
        return manifest.get("files", [])
    return None


def manifest_exists(job_id: str) -> bool:
    """Vérifie si un manifest existe pour un job."""
    filepath = os.path.join(MANIFESTS_DIR, f"{job_id}.json")
    return os.path.exists(filepath)


def delete_manifest(job_id: str) -> bool:
    """
    Supprime le manifest d'un job (à n'utiliser que pour le nettoyage).

    Args:
        job_id: ID du job

    Returns:
        True si supprimé, False sinon
    """
    filepath = os.path.join(MANIFESTS_DIR, f"{job_id}.json")

    if not os.path.exists(filepath):
        return False

    try:
        os.remove(filepath)
        logger.info(f"🗑️ Manifest supprimé: {job_id}")
        return True
    except Exception as e:
        logger.error(f"❌ Erreur suppression manifest {job_id}: {e}")
        return False


def list_manifests() -> List[str]:
    """
    Liste tous les job_ids ayant un manifest stocké.

    Returns:
        Liste des job_ids
    """
    _ensure_manifests_dir()

    try:
        files = os.listdir(MANIFESTS_DIR)
        return [f.replace(".json", "") for f in files if f.endswith(".json")]
    except Exception as e:
        logger.error(f"❌ Erreur listing manifests: {e}")
        return []
