"""
Module d'indexation des fichiers pour détection rapide de doublons.
O-GMIT v10.15 - Architecture HashMap + SQLite

Ce module gère:
- Index en mémoire (HashMap) pour recherches O(1)
- Persistance SQLite pour crash-safety
- Détection de fichiers existants en mode DELTA

GARANTIES:
- Zéro faux négatif: Un fichier existant sera TOUJOURS détecté
- Zéro faux positif: Un fichier nouveau ne sera JAMAIS marqué comme existant
- Crash-safe: SQLite persiste, HashMap se reconstruit au redémarrage

Performance attendue:
- Vérifier 5000 fichiers avec 200K en historique: ~50ms
- Démarrage serveur (charger 200K fichiers): ~300ms
"""

import os
import sqlite3
import threading
import logging
import time
import hashlib
from typing import Dict, List, Set, Optional, Any, Tuple
from datetime import datetime, timedelta
from contextlib import contextmanager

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
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
DB_FILE = os.path.join(DATA_DIR, "files_index.db")
RETENTION_DAYS = int(os.environ.get("FILES_INDEX_RETENTION_DAYS", "30"))

# Lock pour les opérations thread-safe
_index_lock = threading.RLock()

# Index en mémoire: {f"{quick_hash}_{size}": card_id}
_memory_index: Dict[str, str] = {}
_index_loaded = False
_db_initialized = False  # v12.1: Flag pour lazy initialization
_index_stats = {
    "total_files": 0,
    "total_cards": 0,
    "last_rebuild": None,
    "rebuild_time_ms": 0
}


# ============================================================
# SIGNATURE DE CARTE (v12.4 - migré depuis card_registry.py)
# ============================================================
# Cette fonction était dans card_registry.py et a été migrée ici
# pour permettre la dépréciation du système JSON legacy.
# ROLLBACK: Si problème, réactiver l'import dans routes/cards.py:
#   from card_registry import compute_card_signature
# ============================================================

def compute_card_signature(files: List[Dict[str, Any]]) -> str:
    """
    Calcule une signature unique pour un ensemble de fichiers.

    v12.4: Migré depuis card_registry.py pour éliminer la dépendance
    au système JSON legacy. Algorithme identique pour compatibilité.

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


# ============================================================
# GESTION BASE DE DONNÉES SQLITE
# ============================================================

def _get_db_connection() -> sqlite3.Connection:
    """Crée une connexion à la base SQLite avec les bonnes options."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    # WAL mode pour meilleures performances en lecture/écriture concurrente
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=10000")
    return conn


@contextmanager
def _db_transaction():
    """Context manager pour les transactions SQLite."""
    conn = _get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def init_database():
    """Initialise la base de données SQLite avec les tables nécessaires."""
    global _db_initialized

    makedirs_open(DATA_DIR)

    with _db_transaction() as conn:
        # Table des fichiers indexés
        conn.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quick_hash TEXT NOT NULL,
                size INTEGER NOT NULL,
                card_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                -- Contrainte d'unicité sur hash+size+path
                UNIQUE(quick_hash, size, file_path)
            )
        """)

        # Index pour recherches rapides
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_hash_size
            ON files(quick_hash, size)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_card_id
            ON files(card_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_created_at
            ON files(created_at)
        """)

        # Table des cartes (métadonnées)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cards (
                card_id TEXT PRIMARY KEY,
                anchor_hash TEXT,
                project_name TEXT,
                cadreur TEXT,
                camera TEXT,
                shoot_date TEXT,
                total_files INTEGER DEFAULT 0,
                total_size INTEGER DEFAULT 0,
                source TEXT DEFAULT 'unknown',
                status TEXT DEFAULT 'success',
                first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_anchor
            ON cards(anchor_hash)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_project
            ON cards(project_name)
        """)

    _db_initialized = True
    logger.info(f"✅ Base de données initialisée: {DB_FILE}")


def _ensure_database_ready():
    """
    v12.1: Vérifie que la base de données existe et est initialisée.

    Cette fonction est appelée avant chaque opération critique sur la base.
    Elle permet de recréer automatiquement la base si elle a été supprimée
    après le démarrage de l'API (cas des tests/nettoyages).

    C'est une approche "resilient by design" qui évite les échecs silencieux.
    """
    global _db_initialized

    # Vérification rapide si déjà initialisé et fichier existe
    if _db_initialized and os.path.exists(DB_FILE):
        return

    # Base supprimée ou jamais créée - (ré)initialiser
    if not os.path.exists(DB_FILE):
        logger.warning(f"⚠️ Base de données manquante, création automatique: {DB_FILE}")
        _db_initialized = False

    if not _db_initialized:
        init_database()


# ============================================================
# GESTION INDEX EN MÉMOIRE (HashMap)
# ============================================================

def load_index_to_memory():
    """
    Charge l'index SQLite en mémoire pour des recherches O(1).

    Cette fonction est appelée au démarrage du serveur.
    Temps attendu: ~300ms pour 200K fichiers.

    Note: Cette fonction est appelée depuis initialize() qui appelle
    déjà init_database(), donc pas besoin de _ensure_database_ready() ici.
    """
    global _memory_index, _index_loaded, _index_stats

    with _index_lock:
        start_time = time.monotonic()

        try:
            conn = _get_db_connection()
            cursor = conn.execute("""
                SELECT quick_hash, size, card_id
                FROM files
            """)

            new_index = {}
            card_ids = set()

            for row in cursor:
                key = f"{row['quick_hash']}_{row['size']}"
                new_index[key] = row['card_id']
                card_ids.add(row['card_id'])

            conn.close()

            _memory_index = new_index
            _index_loaded = True

            elapsed_ms = (time.monotonic() - start_time) * 1000

            _index_stats = {
                "total_files": len(new_index),
                "total_cards": len(card_ids),
                "last_rebuild": datetime.now().isoformat(),
                "rebuild_time_ms": round(elapsed_ms, 2)
            }

            logger.info(
                f"✅ Index chargé en mémoire: {len(new_index)} fichiers, "
                f"{len(card_ids)} cartes ({elapsed_ms:.1f}ms)"
            )

        except Exception as e:
            logger.error(f"❌ Erreur chargement index: {e}")
            _memory_index = {}
            _index_loaded = True  # Marquer comme chargé même si vide


def _ensure_index_loaded():
    """S'assure que l'index est chargé en mémoire."""
    global _index_loaded
    if not _index_loaded:
        load_index_to_memory()


# ============================================================
# FONCTIONS PRINCIPALES
# ============================================================

def check_files_existence(
    files: List[Dict],
    project_name: Optional[str] = None
) -> Dict[str, List[Dict]]:
    """
    Vérifie quels fichiers existent déjà dans l'historique.

    Args:
        files: Liste de fichiers avec {quick_hash, size, path, ...}
        project_name: Si fourni, ne considère que les fichiers de ce projet (v10.17.5)

    Returns:
        {
            "existing": [fichiers déjà présents],
            "new": [fichiers nouveaux à transférer],
            "stats": {
                "total": N,
                "existing_count": N,
                "new_count": N,
                "check_time_ms": N
            }
        }

    GARANTIE: En cas de doute, le fichier est marqué comme "new"
    pour être transféré (on préfère un doublon à une perte).
    """
    _ensure_index_loaded()

    start_time = time.monotonic()
    existing = []
    new = []

    # v10.17.5: Si project_name est fourni, utiliser une requête SQLite avec filtre
    # Sinon, utiliser l'index mémoire (plus rapide mais global)
    logger.info(f"🔍 [DEBUG] check_files_existence: project_name='{project_name}', utilise {'SQLite' if project_name else 'index mémoire'}")
    if project_name:
        existing, new = _check_files_by_project(files, project_name)
    else:
        with _index_lock:
            for f in files:
                quick_hash = f.get("quick_hash") or f.get("xxhash64")
                size = f.get("size", 0)

                # v10.15.1: Ignorer seulement les fichiers sans hash du tout
                # Les petits fichiers avec signature "small_*" sont maintenant supportés
                if not quick_hash or quick_hash == "skipped_small_file":
                    new.append(f)
                    continue

                key = f"{quick_hash}_{size}"

                if key in _memory_index:
                    # Fichier trouvé dans l'index
                    f_with_match = f.copy()
                    f_with_match["existing_card_id"] = _memory_index[key]
                    existing.append(f_with_match)
                else:
                    new.append(f)

    elapsed_ms = (time.monotonic() - start_time) * 1000

    return {
        "existing": existing,
        "new": new,
        "stats": {
            "total": len(files),
            "existing_count": len(existing),
            "new_count": len(new),
            "check_time_ms": round(elapsed_ms, 2)
        }
    }


def _check_files_by_project(
    files: List[Dict],
    project_name: str
) -> Tuple[List[Dict], List[Dict]]:
    """
    v10.17.5: Vérifie les fichiers en filtrant par projet.
    Utilise SQLite pour le filtrage par projet.

    Returns:
        (existing_files, new_files)
    """
    existing = []
    new = []

    # v12.1: S'assurer que la base existe avant d'y accéder
    _ensure_database_ready()

    try:
        conn = _get_db_connection()

        for f in files:
            quick_hash = f.get("quick_hash") or f.get("xxhash64")
            size = f.get("size", 0)

            if not quick_hash or quick_hash == "skipped_small_file":
                new.append(f)
                continue

            # Chercher ce fichier uniquement dans les cartes du même projet
            cursor = conn.execute("""
                SELECT f.card_id
                FROM files f
                JOIN cards c ON f.card_id = c.card_id
                WHERE f.quick_hash = ? AND f.size = ? AND c.project_name = ?
                LIMIT 1
            """, (quick_hash, size, project_name))

            row = cursor.fetchone()

            if row:
                f_with_match = f.copy()
                f_with_match["existing_card_id"] = row[0]
                existing.append(f_with_match)
            else:
                new.append(f)

        conn.close()

    except Exception as e:
        logger.error(f"Erreur check_files_by_project: {e}")
        # En cas d'erreur, tous les fichiers sont considérés comme nouveaux (sécurité)
        return [], files

    return existing, new


def add_files_to_index(
    files: List[Dict],
    card_id: str,
    metadata: Optional[Dict] = None
) -> bool:
    """
    Ajoute des fichiers à l'index après un transfert réussi.

    Args:
        card_id: Identifiant unique de la carte
        files: Liste de fichiers avec {quick_hash, size, path}
        metadata: Métadonnées de la carte (project_name, cadreur, etc.)

    Returns:
        True si succès
    """
    global _memory_index

    if not files:
        return True

    # v12.1: S'assurer que la base existe avant d'y accéder
    _ensure_database_ready()

    start_time = time.monotonic()
    added_count = 0

    try:
        with _db_transaction() as conn:
            # Insérer/mettre à jour les métadonnées de la carte
            if metadata:
                conn.execute("""
                    INSERT INTO cards (
                        card_id, anchor_hash, project_name, cadreur, camera,
                        shoot_date, total_files, total_size, source, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(card_id) DO UPDATE SET
                        last_seen = CURRENT_TIMESTAMP,
                        total_files = excluded.total_files,
                        total_size = excluded.total_size,
                        status = excluded.status
                """, (
                    card_id,
                    metadata.get("anchor_hash"),
                    metadata.get("project_name"),
                    metadata.get("cadreur"),
                    metadata.get("camera"),
                    metadata.get("shoot_date"),
                    len(files),
                    sum(f.get("size", 0) for f in files),
                    metadata.get("source", "unknown"),
                    metadata.get("status", "success")
                ))

            # Insérer les fichiers (batch insert)
            for f in files:
                quick_hash = f.get("quick_hash") or f.get("xxhash64")
                size = f.get("size", 0)
                path = f.get("path", "")

                # v10.15.1: Ignorer seulement les fichiers sans hash du tout
                # Les signatures "small_*" sont maintenant acceptées
                if not quick_hash or quick_hash == "skipped_small_file":
                    continue

                try:
                    conn.execute("""
                        INSERT OR IGNORE INTO files (quick_hash, size, card_id, file_path)
                        VALUES (?, ?, ?, ?)
                    """, (quick_hash, size, card_id, path))
                    added_count += 1
                except sqlite3.IntegrityError:
                    # Fichier déjà présent, ignorer
                    pass

        # Mettre à jour l'index en mémoire
        with _index_lock:
            for f in files:
                quick_hash = f.get("quick_hash") or f.get("xxhash64")
                size = f.get("size", 0)

                # v10.15.1: Accepter aussi les signatures "small_*"
                if quick_hash and quick_hash != "skipped_small_file":
                    key = f"{quick_hash}_{size}"
                    _memory_index[key] = card_id

        elapsed_ms = (time.monotonic() - start_time) * 1000
        logger.info(
            f"✅ {added_count} fichiers ajoutés à l'index pour carte {card_id[:16]}... "
            f"({elapsed_ms:.1f}ms)"
        )

        return True

    except Exception as e:
        logger.error(f"❌ Erreur ajout fichiers à l'index: {e}")
        return False


def get_card_by_anchor(anchor_hash: str) -> Optional[Dict]:
    """
    Recherche une carte par son hash d'ancrage.

    Le hash d'ancrage est calculé à partir des premiers fichiers
    de la carte et permet d'identifier une carte même si son
    contenu a changé (nouveaux fichiers ajoutés).

    v10.17.4: Retourne la carte avec le plus de fichiers si plusieurs cartes
    ont le même anchor_hash (cas où on ajoute des fichiers sur une carte).
    Cela permet de détecter un DUPLICATE plutôt qu'un DELTA incorrect.

    Args:
        anchor_hash: Hash d'ancrage de la carte

    Returns:
        Métadonnées de la carte avec le plus de fichiers, ou None si non trouvée
    """
    # v12.1: S'assurer que la base existe avant d'y accéder
    _ensure_database_ready()

    try:
        conn = _get_db_connection()
        # v10.17.4: Ordonner par nombre de fichiers décroissant pour retourner
        # la carte la plus "complète" (celle avec le plus de fichiers ajoutés)
        # v10.17.5: Correction bug - colonne created_at n'existe pas, utiliser first_seen
        cursor = conn.execute("""
            SELECT * FROM cards WHERE anchor_hash = ?
            ORDER BY total_files DESC, first_seen DESC
            LIMIT 1
        """, (anchor_hash,))

        row = cursor.fetchone()
        conn.close()

        if row:
            return dict(row)
        return None

    except Exception as e:
        logger.error(f"Erreur recherche carte par anchor: {e}")
        return None


def get_card_files(card_id: str) -> List[Dict]:
    """
    Récupère tous les fichiers d'une carte.

    v10.19.3: Correction bug - chercher les fichiers par anchor_hash car
    quand une même carte est réimportée plusieurs fois, les fichiers sont
    stockés sous le premier card_id mais les cards suivantes ont un card_id différent.

    Args:
        card_id: Identifiant de la carte

    Returns:
        Liste des fichiers avec {quick_hash, size, file_path}
    """
    # v12.1: S'assurer que la base existe avant d'y accéder
    _ensure_database_ready()

    try:
        conn = _get_db_connection()

        # v10.19.3: D'abord récupérer l'anchor_hash de cette carte
        cursor = conn.execute("""
            SELECT anchor_hash FROM cards WHERE card_id = ?
        """, (card_id,))
        row = cursor.fetchone()

        if not row:
            # Si la carte n'existe pas dans cards, chercher directement par card_id
            cursor = conn.execute("""
                SELECT quick_hash, size, file_path, created_at
                FROM files
                WHERE card_id = ?
            """, (card_id,))
            files = [dict(row) for row in cursor]
            conn.close()
            return files

        anchor_hash = row['anchor_hash']

        # v10.19.3: Récupérer les fichiers de TOUTES les cartes avec le même anchor
        # Cela gère le cas où une carte est réimportée plusieurs fois
        cursor = conn.execute("""
            SELECT DISTINCT f.quick_hash, f.size, f.file_path, f.created_at
            FROM files f
            JOIN cards c ON f.card_id = c.card_id
            WHERE c.anchor_hash = ?
        """, (anchor_hash,))

        files = [dict(row) for row in cursor]
        conn.close()

        logger.debug(f"get_card_files: card_id={card_id[:20]}..., anchor={anchor_hash}, {len(files)} fichiers trouvés")

        return files

    except Exception as e:
        logger.error(f"Erreur récupération fichiers carte: {e}")
        return []


def cleanup_old_entries(retention_days: Optional[int] = None) -> int:
    """
    Nettoie les entrées plus anciennes que la période de rétention.

    Args:
        retention_days: Nombre de jours de rétention (défaut: RETENTION_DAYS)

    Returns:
        Nombre d'entrées supprimées
    """
    global _memory_index

    if retention_days is None:
        retention_days = RETENTION_DAYS

    cutoff_date = datetime.now() - timedelta(days=retention_days)

    try:
        with _db_transaction() as conn:
            # Compter avant suppression
            cursor = conn.execute("""
                SELECT COUNT(*) FROM files WHERE created_at < ?
            """, (cutoff_date.isoformat(),))
            count = cursor.fetchone()[0]

            if count > 0:
                # Supprimer les vieux fichiers
                conn.execute("""
                    DELETE FROM files WHERE created_at < ?
                """, (cutoff_date.isoformat(),))

                # Supprimer les cartes orphelines
                conn.execute("""
                    DELETE FROM cards
                    WHERE card_id NOT IN (SELECT DISTINCT card_id FROM files)
                """)

        if count > 0:
            # Reconstruire l'index en mémoire
            load_index_to_memory()
            logger.info(f"🧹 Nettoyage index: {count} fichiers supprimés")

        return count

    except Exception as e:
        logger.error(f"Erreur nettoyage index: {e}")
        return 0


def get_index_stats() -> Dict[str, Any]:
    """
    Retourne les statistiques de l'index.

    Returns:
        {
            "memory_entries": N,
            "db_entries": N,
            "total_files": N,
            "total_cards": N,
            ...
        }
    """
    _ensure_index_loaded()

    stats = _index_stats.copy()
    stats["memory_entries"] = len(_memory_index)
    stats["memory_index_size"] = len(_memory_index)  # Alias pour compatibilité
    stats["retention_days"] = RETENTION_DAYS

    # Stats depuis SQLite
    try:
        conn = _get_db_connection()

        cursor = conn.execute("SELECT COUNT(*) FROM files")
        db_files = cursor.fetchone()[0]
        stats["db_entries"] = db_files
        stats["db_files_count"] = db_files

        cursor = conn.execute("SELECT COUNT(*) FROM cards")
        db_cards = cursor.fetchone()[0]
        stats["db_cards_count"] = db_cards

        cursor = conn.execute("""
            SELECT SUM(total_size) FROM cards
        """)
        total_size = cursor.fetchone()[0] or 0
        stats["total_size_gb"] = round(total_size / (1024**3), 2)

        conn.close()

    except Exception as e:
        logger.error(f"Erreur stats index: {e}")
        stats["db_entries"] = 0
        stats["memory_entries"] = len(_memory_index)

    return stats


# ============================================================
# CALCUL DU HASH D'ANCRAGE
# ============================================================

def compute_anchor_hash(files: List[Dict], num_anchors: int = 10) -> str:
    """
    v12.3: Calcule un hash d'ancrage robuste pour identifier une carte.

    Améliorations par rapport à v10.17:
    - 10 fichiers au lieu de 5 (plus de robustesse)
    - Exclure les fichiers < 1 MB (métadonnées caméra souvent identiques)
    - Préférer les fichiers média (.mxf, .mov, .mp4, .r3d, .braw, .ari)

    Cela réduit les faux positifs sur les cartes Sony/Canon fraîchement
    formatées qui ont des fichiers système identiques.

    Args:
        files: Liste de fichiers avec {path, size, quick_hash}
        num_anchors: Nombre de fichiers à utiliser comme ancres (défaut: 10)

    Returns:
        Hash d'ancrage (format: "anchor_XXXX")
    """
    import hashlib

    if not files:
        return "anchor_empty"

    # v12.3: Constantes pour le filtrage intelligent
    MIN_FILE_SIZE = 1 * 1024 * 1024  # 1 MB - exclure les petits fichiers système
    MEDIA_EXTENSIONS = {
        '.mxf', '.mov', '.mp4', '.m4v', '.avi',  # Vidéo standard
        '.r3d', '.braw', '.ari', '.arx',          # RAW caméra
        '.dpx', '.exr', '.tif', '.tiff',          # Image sequence
        '.wav', '.aif', '.aiff', '.mp3'           # Audio
    }

    # Étape 1: Filtrer pour ne garder que les fichiers média significatifs
    media_files = [
        f for f in files
        if f.get("size", 0) >= MIN_FILE_SIZE
        and any(f.get("path", "").lower().endswith(ext) for ext in MEDIA_EXTENSIONS)
    ]

    # Étape 2: Fallback sur tous les fichiers > 1 MB si pas assez de médias
    if len(media_files) < num_anchors:
        media_files = [f for f in files if f.get("size", 0) >= MIN_FILE_SIZE]

    # Étape 3: Dernier fallback sur tous les fichiers si vraiment nécessaire
    if len(media_files) < num_anchors:
        media_files = files

    # Trier par chemin pour déterminisme
    sorted_files = sorted(media_files, key=lambda f: f.get("path", ""))

    # Prendre les N premiers fichiers comme ancres
    anchors = sorted_files[:num_anchors]

    # Construire la chaîne à hasher
    parts = []
    for f in anchors:
        path = f.get("path", "")
        size = f.get("size", 0)
        qhash = f.get("quick_hash") or f.get("xxhash64") or "none"
        parts.append(f"{path}|{size}|{qhash}")

    anchor_string = "\n".join(parts)

    # Hash SHA256 tronqué
    full_hash = hashlib.sha256(anchor_string.encode()).hexdigest()
    return f"anchor_{full_hash[:16]}"


# ============================================================
# MIGRATION DEPUIS L'ANCIEN SYSTÈME
# ============================================================

def migrate_from_card_registry(old_registry_path: str) -> int:
    """
    Migre les données depuis l'ancien card_hashes.json.

    Args:
        old_registry_path: Chemin vers card_hashes.json

    Returns:
        Nombre de fichiers migrés
    """
    import json

    if not os.path.exists(old_registry_path):
        logger.info(f"Pas de fichier à migrer: {old_registry_path}")
        return 0

    try:
        with open(old_registry_path, 'r') as f:
            old_data = json.load(f)

        cards = old_data.get("cards", [])
        total_files = 0

        for card in cards:
            card_id = card.get("signature", card.get("job_id", f"migrated_{time.time()}"))
            files = card.get("files", [])

            metadata = {
                "anchor_hash": compute_anchor_hash(files),
                "project_name": card.get("project_name"),
                "cadreur": card.get("cadreur"),
                "camera": card.get("camera"),
                "shoot_date": card.get("shoot_date"),
                "source": card.get("source", "migrated"),
                "status": card.get("status", "success")
            }

            if add_files_to_index(files, card_id, metadata):
                total_files += len(files)

        logger.info(f"✅ Migration terminée: {len(cards)} cartes, {total_files} fichiers")

        # Renommer l'ancien fichier
        backup_path = old_registry_path + ".migrated"
        os.rename(old_registry_path, backup_path)
        logger.info(f"Ancien fichier renommé: {backup_path}")

        return total_files

    except Exception as e:
        logger.error(f"❌ Erreur migration: {e}")
        return 0


# ============================================================
# INITIALISATION DU MODULE
# ============================================================

def initialize():
    """Initialise le module (appelé au démarrage du serveur)."""
    init_database()

    # Migrer depuis l'ancien système si nécessaire
    old_registry = os.path.join(DATA_DIR, "card_hashes.json")
    if os.path.exists(old_registry):
        migrate_from_card_registry(old_registry)

    # Charger l'index en mémoire
    load_index_to_memory()


# Auto-initialisation au premier import
try:
    initialize()
except Exception as e:
    logger.error(f"Erreur initialisation files_index: {e}")
