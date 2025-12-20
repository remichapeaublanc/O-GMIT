"""
============================================================
v12.4: MODULE DÉPRÉCIÉ - NE PLUS UTILISER
============================================================

Ce module est DÉPRÉCIÉ depuis v12.4 et remplacé par files_index.py (SQLite).

RAISON DE LA DÉPRÉCIATION:
- Le système JSON (card_hashes.json) est remplacé par SQLite (files_index.db)
- compute_card_signature() a été migré vers files_index.py
- cleanup_old_entries() est remplacé par files_index.cleanup_old_entries()

ROLLBACK (si problèmes):
1. Dans routes/cards.py, réactiver les imports commentés en haut du fichier
2. Décommenter l'endpoint /api/cards/cleanup
3. Redémarrer l'API

SUPPRESSION DÉFINITIVE:
Ce fichier sera supprimé en v13.0 après validation de la migration.

============================================================
ANCIEN CONTENU CI-DESSOUS (conservé pour référence/rollback)
============================================================

Module de gestion du registre des cartes (signatures et hash)
O-GMIT v10.4 - Détection doublons robuste

Ce module gère:
- Stockage des signatures de cartes uploadées
- Détection de doublons (carte identique)
- Détection de delta (carte avec nouveaux fichiers)
- Nettoyage automatique des entrées anciennes

IMPORTANT: Ce module est indépendant de l'ancien système de détection
utilisé par l'agent macOS v9.6 (/api/jobs/check). Les deux coexistent.

API-M05: Optimisation mémoire - Index en cache pour éviter de charger
toutes les cartes en mémoire à chaque requête.
"""

import os
import json
import time
import hashlib
import logging
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# Configuration
# Déplacé vers /data pour faciliter le nettoyage des tests
# Utilise la même variable d'environnement que state.py pour cohérence
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
CARD_REGISTRY_FILE = os.path.join(DATA_DIR, "card_hashes.json")
RETENTION_DAYS = 30  # Durée de rétention des signatures
CLEANUP_INTERVAL_HOURS = 24  # Nettoyage automatique toutes les 24h
MAX_CARDS_IN_MEMORY = 500  # API-M05: Limite de cartes à charger en mémoire

# Lock pour les opérations concurrentes
_registry_lock = threading.RLock()

# API-M05: Cache d'index pour recherches rapides (évite de charger tout le registre)
_signature_index: Dict[str, int] = {}  # signature -> index dans cards[]
_hash_index: Dict[str, List[int]] = {}  # quick_hash_size -> [indices cartes]
_index_valid = False
_index_card_count = 0


def _load_registry() -> Dict[str, Any]:
    """Charge le registre des cartes depuis le fichier JSON."""
    if not os.path.exists(CARD_REGISTRY_FILE):
        return {
            "version": "1.0",
            "last_cleanup": datetime.now().isoformat(),
            "retention_days": RETENTION_DAYS,
            "cards": []
        }

    try:
        with open(CARD_REGISTRY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Erreur lecture card_hashes.json: {e}")
        return {
            "version": "1.0",
            "last_cleanup": datetime.now().isoformat(),
            "retention_days": RETENTION_DAYS,
            "cards": []
        }


def _save_registry(registry: Dict[str, Any]):
    """Sauvegarde le registre des cartes."""
    global _index_valid
    try:
        with open(CARD_REGISTRY_FILE, 'w', encoding='utf-8') as f:
            json.dump(registry, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())  # API-M04: Protection corruption
        # API-M05: Invalider le cache après modification
        _index_valid = False
    except Exception as e:
        logger.error(f"Erreur sauvegarde card_hashes.json: {e}")


def _rebuild_index(registry: Dict[str, Any]):
    """
    API-M05: Reconstruit les index en mémoire pour recherches rapides.
    Appelé une seule fois au démarrage ou après invalidation.
    """
    global _signature_index, _hash_index, _index_valid, _index_card_count

    _signature_index = {}
    _hash_index = {}

    cards = registry.get("cards", [])
    _index_card_count = len(cards)

    for idx, card in enumerate(cards):
        # Index par signature
        sig = card.get("signature")
        if sig:
            _signature_index[sig] = idx

        # Index par hash de fichiers (pour détection delta)
        # Seulement pour les cartes en succès
        if card.get("status") != "success":
            continue

        for file_info in card.get("files", []):
            qh = file_info.get("quick_hash")
            size = file_info.get("size", 0)

            if qh and qh != "skipped_small_file":
                key = f"{qh}_{size}"
                if key not in _hash_index:
                    _hash_index[key] = []
                _hash_index[key].append(idx)

    _index_valid = True
    logger.debug(f"API-M05: Index reconstruit ({len(_signature_index)} signatures, {len(_hash_index)} hashes)")


def _ensure_index(registry: Dict[str, Any]):
    """API-M05: S'assure que l'index est valide, le reconstruit si nécessaire."""
    global _index_valid, _index_card_count

    current_count = len(registry.get("cards", []))

    # Reconstruire si invalide ou si le nombre de cartes a changé
    if not _index_valid or current_count != _index_card_count:
        _rebuild_index(registry)


def compute_card_signature(files: List[Dict[str, Any]]) -> str:
    """
    Calcule une signature unique pour un ensemble de fichiers.

    Args:
        files: Liste de fichiers avec {path, size, quick_hash}

    Returns:
        Signature hexadécimale SHA256 (64 caractères)
    """
    # Trier les fichiers par chemin pour avoir une signature déterministe
    sorted_files = sorted(files, key=lambda f: f.get("path", ""))

    # Construire la chaîne à hasher
    signature_parts = []
    for f in sorted_files:
        path = f.get("path", "")
        size = f.get("size", 0)
        quick_hash = f.get("quick_hash", "none")
        signature_parts.append(f"{path}|{size}|{quick_hash}")

    signature_string = "\n".join(signature_parts)

    # Hash SHA256 de l'ensemble
    return hashlib.sha256(signature_string.encode('utf-8')).hexdigest()


def check_card(
    signature: str,
    files: List[Dict[str, Any]],
    project_name: str
) -> Dict[str, Any]:
    """
    Vérifie si une carte (ou ses fichiers) existe déjà dans le registre.

    API-M05: Utilise maintenant un index en cache pour les recherches,
    évitant de parcourir toutes les cartes à chaque requête.

    Args:
        signature: Signature de la carte calculée par compute_card_signature()
        files: Liste des fichiers avec leurs hash
        project_name: Nom du projet actuel

    Returns:
        {
            "status": "NEW" | "EXACT_MATCH" | "PARTIAL_MATCH",
            "previous_card": {...} si match,
            "matching_files": [...] si partial,
            "new_files": [...] si partial
        }
    """
    with _registry_lock:
        registry = _load_registry()

        # API-M05: S'assurer que l'index est à jour
        _ensure_index(registry)
        cards = registry.get("cards", [])

        # 1. Chercher une correspondance exacte de signature via l'index
        if signature in _signature_index:
            idx = _signature_index[signature]
            if idx < len(cards):
                card = cards[idx]
                logger.info(f"Carte identique trouvée: {signature[:16]}... (job: {card.get('job_id')})")
                return {
                    "status": "EXACT_MATCH",
                    "previous_card": {
                        "signature": card.get("signature"),
                        "project_name": card.get("project_name"),
                        "created_at": card.get("created_at"),
                        "status": card.get("status"),
                        "job_id": card.get("job_id"),
                        "cadreur": card.get("cadreur"),
                        "camera": card.get("camera"),
                        "shoot_date": card.get("shoot_date"),
                        "total_size": card.get("total_size"),
                        "files_count": card.get("files_count")
                    }
                }

        # 2. Chercher des fichiers individuels déjà présents (détection delta)
        # API-M05: Utiliser l'index _hash_index au lieu de parcourir toutes les cartes
        # Pour les petits fichiers, on doit encore parcourir (pas indexés par nom)
        existing_small_files = {}  # {filename_size: {card_info}}

        # Construire l'index des petits fichiers seulement si nécessaire
        has_small_files = any(
            f.get("quick_hash") == "skipped_small_file" or not f.get("quick_hash")
            for f in files
        )

        if has_small_files:
            for card in cards:
                if card.get("status") != "success":
                    continue
                for file_info in card.get("files", []):
                    qh = file_info.get("quick_hash")
                    if qh == "skipped_small_file" or not qh:
                        path = file_info.get("path", "")
                        size = file_info.get("size", 0)
                        filename = path.split("/")[-1] if "/" in path else path
                        key = f"{filename}_{size}"
                        if key not in existing_small_files:
                            existing_small_files[key] = {
                                "card_project": card.get("project_name"),
                                "card_date": card.get("shoot_date"),
                                "card_job_id": card.get("job_id"),
                                "file_path": path
                            }

        # Comparer les fichiers de la nouvelle carte
        matching_files = []
        new_files = []

        for f in files:
            qh = f.get("quick_hash")
            size = f.get("size", 0)
            path = f.get("path", "")

            if qh and qh != "skipped_small_file":
                # API-M05: Gros fichier - utiliser l'index _hash_index
                key = f"{qh}_{size}"
                if key in _hash_index and _hash_index[key]:
                    # Récupérer les infos de la première carte correspondante
                    card_idx = _hash_index[key][0]
                    if card_idx < len(cards):
                        card = cards[card_idx]
                        matching_files.append({
                            "path": path,
                            "size": size,
                            "quick_hash": qh,
                            "existing_in": {
                                "card_project": card.get("project_name"),
                                "card_date": card.get("shoot_date"),
                                "card_job_id": card.get("job_id"),
                                "file_path": path
                            }
                        })
                    else:
                        new_files.append(f)
                else:
                    new_files.append(f)
            else:
                # Petit fichier: vérifier par nom de fichier + taille
                filename = path.split("/")[-1] if "/" in path else path
                key = f"{filename}_{size}"
                if key in existing_small_files:
                    matching_files.append({
                        "path": path,
                        "size": size,
                        "quick_hash": qh,
                        "existing_in": existing_small_files[key]
                    })
                else:
                    new_files.append(f)

        # 3. Déterminer le résultat
        if len(matching_files) > 0 and len(new_files) > 0:
            logger.info(f"Carte partielle: {len(matching_files)} fichiers existants, {len(new_files)} nouveaux")
            return {
                "status": "PARTIAL_MATCH",
                "matching_files_count": len(matching_files),
                "new_files_count": len(new_files),
                "matching_files": matching_files[:10],  # Limiter pour la réponse
                "new_files": new_files
            }
        elif len(matching_files) > 0 and len(new_files) == 0:
            # Tous les fichiers existent mais signature différente
            # Cas rare: structure de dossiers différente ?
            logger.info(f"Tous les fichiers existent mais signature différente")
            return {
                "status": "EXACT_MATCH",
                "previous_card": {
                    "note": "Fichiers identiques mais structure différente",
                    "matching_files_count": len(matching_files)
                }
            }

        # Carte totalement nouvelle
        logger.info(f"Nouvelle carte: {signature[:16]}...")
        return {
            "status": "NEW"
        }


def register_card(
    signature: str,
    files: List[Dict[str, Any]],
    project_name: str,
    job_id: str,
    cadreur: str,
    camera: str,
    shoot_date: str,
    status: str = "success",
    source: str = "pwa"
) -> bool:
    """
    Enregistre une carte dans le registre après upload réussi.

    Args:
        signature: Signature de la carte
        files: Liste des fichiers avec leurs hash
        project_name: Nom du projet
        job_id: ID du job associé
        cadreur: Nom du cadreur
        camera: Type de caméra
        shoot_date: Date de tournage
        status: "success" ou "error"
        source: "pwa" ou "agent"

    Returns:
        True si enregistrement réussi
    """
    with _registry_lock:
        registry = _load_registry()

        # Calculer la taille totale
        total_size = sum(f.get("size", 0) for f in files)

        card_entry = {
            "signature": signature,
            "project_name": project_name,
            "created_at": datetime.now().isoformat(),
            "source": source,
            "status": status,
            "job_id": job_id,
            "cadreur": cadreur,
            "camera": camera,
            "shoot_date": shoot_date,
            "total_size": total_size,
            "files_count": len(files),
            "files": files  # Stocker tous les fichiers pour la détection delta
        }

        registry["cards"].append(card_entry)
        _save_registry(registry)

        logger.info(f"Carte enregistrée: {signature[:16]}... ({len(files)} fichiers, {total_size / (1024**3):.2f} GB)")
        return True


def update_card_status(signature: str, new_status: str, job_id: Optional[str] = None) -> bool:
    """
    Met à jour le statut d'une carte (ex: error -> success après réparation).

    Args:
        signature: Signature de la carte
        new_status: Nouveau statut ("success" ou "error")
        job_id: Nouveau job_id si applicable

    Returns:
        True si mise à jour réussie
    """
    with _registry_lock:
        registry = _load_registry()

        for card in registry.get("cards", []):
            if card.get("signature") == signature:
                old_status = card.get("status")
                card["status"] = new_status
                card["updated_at"] = datetime.now().isoformat()
                if job_id:
                    card["job_id"] = job_id

                _save_registry(registry)
                logger.info(f"Carte mise à jour: {signature[:16]}... ({old_status} -> {new_status})")
                return True

        logger.warning(f"Carte non trouvée pour mise à jour: {signature[:16]}...")
        return False


def cleanup_old_entries() -> int:
    """
    Nettoie les entrées plus anciennes que RETENTION_DAYS.

    Returns:
        Nombre d'entrées supprimées
    """
    with _registry_lock:
        registry = _load_registry()

        cutoff_time = time.time() - (RETENTION_DAYS * 24 * 60 * 60)
        original_count = len(registry.get("cards", []))

        # Filtrer les cartes récentes
        registry["cards"] = [
            card for card in registry.get("cards", [])
            if _parse_timestamp(card.get("created_at", "")) > cutoff_time
        ]

        removed_count = original_count - len(registry["cards"])

        if removed_count > 0:
            registry["last_cleanup"] = datetime.now().isoformat()
            _save_registry(registry)
            logger.info(f"Nettoyage registre: {removed_count} carte(s) supprimée(s)")

        return removed_count


def _parse_timestamp(iso_string: str) -> float:
    """Convertit une date ISO en timestamp."""
    try:
        dt = datetime.fromisoformat(iso_string.replace('Z', '+00:00'))
        return dt.timestamp()
    except Exception as e:
        # v12.8.0: Logger l'erreur de parsing
        logger.debug(f"Erreur parsing timestamp '{iso_string}': {e}")
        return 0


def get_registry_stats() -> Dict[str, Any]:
    """
    Retourne des statistiques sur le registre.
    """
    with _registry_lock:
        registry = _load_registry()

        cards = registry.get("cards", [])
        total_files = sum(card.get("files_count", 0) for card in cards)
        total_size = sum(card.get("total_size", 0) for card in cards)

        by_status = {}
        for card in cards:
            status = card.get("status", "unknown")
            by_status[status] = by_status.get(status, 0) + 1

        return {
            "total_cards": len(cards),
            "total_files": total_files,
            "total_size_gb": round(total_size / (1024**3), 2),
            "by_status": by_status,
            "retention_days": registry.get("retention_days", RETENTION_DAYS),
            "last_cleanup": registry.get("last_cleanup")
        }


# Initialisation du module
logger.info("Registre de cartes initialisé (card_registry v1.0)")
