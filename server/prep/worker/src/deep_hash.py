"""
O-GMIT Brique 2 - Deep Hash (Signature Fichier Améliorée)
==========================================================
Calcul de signature rapide mais fiable pour gros fichiers vidéo.

Contrairement au quick_hash de Brique 1 (optimisé pour cartes SD lentes),
ce deep_hash est optimisé pour le cache SSD du serveur avec lecture
aléatoire rapide.

Algorithme:
- SHA256 de: premier 1Mo + 1Mo au milieu + dernier 1Mo + taille fichier
- Temps estimé: ~100ms pour un fichier de 25 Go sur SSD
- Fiabilité: >99.99% (collision quasi impossible)

v1.0 - 2025-12-08
v1.1 - 2025-12-28 - Copie pour worker (déduplication proxies)
"""

import os
import hashlib
import logging
from pathlib import Path
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# Taille des chunks à lire (1 Mo)
CHUNK_SIZE = 1024 * 1024  # 1 Mo


def compute_deep_hash(file_path: str) -> Optional[str]:
    """
    Calcule le deep_hash d'un fichier.

    Lit 3 chunks de 1 Mo:
    - Début du fichier (offset 0)
    - Milieu du fichier (offset = taille/2 - chunk/2)
    - Fin du fichier (offset = taille - chunk)

    Args:
        file_path: Chemin complet du fichier

    Returns:
        Hash SHA256 hexadécimal (64 caractères) ou None si erreur
    """
    try:
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"Fichier non trouvé: {file_path}")
            return None

        file_size = path.stat().st_size

        # Pour les très petits fichiers, hasher tout le contenu
        if file_size <= CHUNK_SIZE * 3:
            return _hash_small_file(file_path)

        hasher = hashlib.sha256()

        with open(file_path, "rb") as f:
            # 1. Chunk début (offset 0)
            f.seek(0)
            chunk_start = f.read(CHUNK_SIZE)
            hasher.update(chunk_start)

            # 2. Chunk milieu (centré)
            middle_offset = (file_size // 2) - (CHUNK_SIZE // 2)
            f.seek(middle_offset)
            chunk_middle = f.read(CHUNK_SIZE)
            hasher.update(chunk_middle)

            # 3. Chunk fin
            end_offset = file_size - CHUNK_SIZE
            f.seek(end_offset)
            chunk_end = f.read(CHUNK_SIZE)
            hasher.update(chunk_end)

        # 4. Ajouter la taille du fichier au hash
        hasher.update(str(file_size).encode())

        return hasher.hexdigest()

    except PermissionError:
        logger.error(f"Permission refusée: {file_path}")
        return None
    except OSError as e:
        logger.error(f"Erreur lecture fichier {file_path}: {e}")
        return None
    except Exception as e:
        logger.error(f"Erreur inattendue deep_hash {file_path}: {e}")
        return None


def _hash_small_file(file_path: str) -> Optional[str]:
    """Hash complet pour fichiers <= 3 Mo."""
    try:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception as e:
        logger.error(f"Erreur hash petit fichier {file_path}: {e}")
        return None


def compute_deep_hash_with_meta(file_path: str) -> Optional[Tuple[str, int]]:
    """
    Calcule le deep_hash et retourne aussi la taille du fichier.

    Returns:
        Tuple (hash, file_size) ou None si erreur
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return None

        file_size = path.stat().st_size
        hash_value = compute_deep_hash(file_path)

        if hash_value:
            return (hash_value, file_size)
        return None

    except Exception as e:
        logger.error(f"Erreur deep_hash_with_meta {file_path}: {e}")
        return None
