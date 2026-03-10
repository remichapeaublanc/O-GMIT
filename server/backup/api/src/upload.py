"""
Module de gestion des uploads HTTP chunked pour PWA
O-GMIT v10.0 - Solution Web Pure (Multi-OS, Zero Install)

Ce module ajoute le support des uploads via navigateur web,
permettant aux utilisateurs sur n'importe quel OS d'envoyer
leurs rushes sans installer d'agent.

IMPORTANT: Ce module est ADDITIF et ne modifie pas le comportement
existant de l'agent Python. Les deux peuvent coexister.
"""

import os
import json
import time
import uuid
import shutil
import logging
import threading
import re
import xxhash
from typing import Dict, Any, List, Optional
from pathlib import Path

# Import state pour créer les jobs dans tasks.json (v10.10)
from state import add_new_job, update_job_status, get_job

# v10.14: Import gestion des devices bloqués
from blocked_devices import is_device_blocked, block_device

# v11.1.1: Import scanner pour mesurer la taille réelle transférée
from transfer_scanner import _scan_destination

# v12.1: Import vérification intégrité (même logique que agent macOS)
from routes.jobs_verify import verify_integrity_task

# v11.5.3: Import config pour validation project_name (principe "Le Serveur décide")
# v13.1.0: Import get_operators pour déterminer CREW/GUESTS
from config_lists import get_client_config, get_operators

# v12.1: Import module paths pour chemins uniformes
import paths

logger = logging.getLogger(__name__)

# v10.14.2: Import des constantes centralisées
from constants import (
    CHUNK_SIZE_DEFAULT,
    UPLOAD_TIMEOUT_HOURS,
    MAX_UPLOAD_SIZE_GB,
    MAX_CONCURRENT_UPLOADS,
    QUICK_HASH_SAMPLE_SIZE,
    QUICK_HASH_THRESHOLD
)

# Configuration chemins (restent en variables d'environnement)
UPLOADS_DIR = os.environ.get("UPLOADS_DIR", "/app/mnt_data/.uploads_temp")
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")


# =============================================================================
# v14.1: Helper pour création de dossiers avec permissions ouvertes (777)
# =============================================================================

def makedirs_open(path: str, mode: int = 0o777) -> None:
    """
    Crée un dossier (et ses parents) avec permissions ouvertes (777 par défaut).

    Contourne le umask système en appliquant chmod après création.
    Permet l'accès SMB par tous les utilisateurs (remi, ogmit, etc.)

    Args:
        path: Chemin du dossier à créer
        mode: Permissions (défaut: 0o777 = rwxrwxrwx)
    """
    if os.path.exists(path):
        # S'assurer que le dossier existant a les bonnes permissions
        try:
            os.chmod(path, mode)
        except Exception:
            pass  # Ignorer les erreurs si on ne peut pas modifier
        return

    # Créer les dossiers parents qui n'existent pas
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    # Créer chaque dossier avec les bonnes permissions
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            # Race condition: un autre process a créé le dossier
            try:
                os.chmod(dir_path, mode)
            except Exception:
                pass


# Lock pour les opérations concurrentes
_uploads_lock = threading.RLock()

# v12.8.0: Cache mémoire pour l'activité des uploads PWA
# Évite les I/O JSON à chaque requête update-status (cause de surcharge API)
# Structure: {upload_id: {"job_id": str, "updated_at": float}}
_uploads_activity_cache: Dict[str, Dict[str, Any]] = {}
_activity_cache_lock = threading.Lock()

# SEC: Locks par fichier pour éviter les race conditions lors de l'écriture des chunks
_file_locks: Dict[str, threading.Lock] = {}
_file_locks_lock = threading.Lock()  # Lock pour accéder au dictionnaire de locks

# v12.8.0: Fonctions helper pour le cache d'activité uploads
def _register_upload_activity(upload_id: str, job_id: str):
    """Enregistre un nouvel upload dans le cache d'activité."""
    with _activity_cache_lock:
        _uploads_activity_cache[upload_id] = {
            "job_id": job_id,
            "updated_at": time.time()
        }


def _update_upload_activity(upload_id: str) -> Optional[str]:
    """
    Met à jour le timestamp d'activité et retourne le job_id.
    Retourne None si l'upload n'est pas dans le cache.
    """
    with _activity_cache_lock:
        if upload_id in _uploads_activity_cache:
            _uploads_activity_cache[upload_id]["updated_at"] = time.time()
            return _uploads_activity_cache[upload_id]["job_id"]
    return None


def _get_job_id_for_upload(upload_id: str) -> Optional[str]:
    """
    Récupère le job_id depuis le cache (rapide) ou le JSON (fallback).
    Peuple le cache si nécessaire.
    """
    # 1. Essayer le cache d'abord (rapide, pas de lock lourd)
    with _activity_cache_lock:
        if upload_id in _uploads_activity_cache:
            return _uploads_activity_cache[upload_id]["job_id"]

    # 2. Fallback: lire le JSON (pour uploads créés avant redémarrage)
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)
        if upload_info:
            job_id = upload_info.get("job_id")
            if job_id:
                # Peupler le cache pour les prochains appels
                with _activity_cache_lock:
                    _uploads_activity_cache[upload_id] = {
                        "job_id": job_id,
                        "updated_at": time.time()
                    }
                return job_id
    return None


def _remove_upload_activity(upload_id: str):
    """Supprime un upload du cache d'activité."""
    with _activity_cache_lock:
        _uploads_activity_cache.pop(upload_id, None)


def _get_file_lock(file_key: str) -> threading.Lock:
    """
    Retourne un lock dédié pour un fichier spécifique.
    Crée le lock s'il n'existe pas encore.
    """
    with _file_locks_lock:
        if file_key not in _file_locks:
            _file_locks[file_key] = threading.Lock()
        return _file_locks[file_key]

def _release_file_lock(file_key: str):
    """
    Supprime le lock d'un fichier (appelé après complétion de l'upload).
    """
    with _file_locks_lock:
        if file_key in _file_locks:
            del _file_locks[file_key]


# ============================================================
# v11.5.3: VALIDATION PROJECT_NAME (Principe "Le Serveur décide")
# ============================================================

def validate_project_name(client_project_name: str) -> str:
    """
    Valide et normalise le project_name selon le principe "Le Serveur décide".

    Logique:
    1. Si un seul projet configuré → utiliser ce projet (ignorer ce que l'agent envoie)
    2. Si plusieurs projets configurés:
       - Si client_project_name est dans la liste → OK, utiliser celui-ci
       - Si client_project_name est vide/invalide → utiliser le projet par défaut
    3. Le serveur logge toujours quand il corrige une valeur

    Args:
        client_project_name: Le project_name envoyé par l'agent/PWA (peut être vide)

    Returns:
        Le project_name validé à utiliser
    """
    config = get_client_config()

    default_project = config.get("project_name", "UNKNOWN_PROJECT")
    available_projects = config.get("projects", [default_project])

    # Normaliser la valeur reçue
    client_value = (client_project_name or "").strip()

    # Cas 1: Un seul projet configuré → toujours utiliser celui-ci
    if len(available_projects) == 1:
        server_project = available_projects[0]
        if client_value and client_value != server_project:
            logger.info(f"📋 [SERVER_DECIDES] Un seul projet configuré. "
                       f"Ignoré valeur client '{client_value}', utilisation: '{server_project}'")
        elif not client_value:
            logger.info(f"📋 [SERVER_DECIDES] project_name vide, utilisation projet unique: '{server_project}'")
        return server_project

    # Cas 2: Plusieurs projets configurés
    if client_value:
        # Vérifier si le projet demandé existe dans la liste
        if client_value in available_projects:
            logger.debug(f"✅ project_name '{client_value}' validé (dans la liste autorisée)")
            return client_value
        else:
            # Projet demandé n'existe pas → fallback sur défaut
            logger.warning(f"⚠️ [SERVER_DECIDES] project_name '{client_value}' non autorisé. "
                          f"Projets disponibles: {available_projects}. "
                          f"Utilisation du projet par défaut: '{default_project}'")
            return default_project
    else:
        # Pas de projet spécifié → utiliser le défaut
        logger.info(f"📋 [SERVER_DECIDES] project_name vide, utilisation défaut: '{default_project}'")
        return default_project


# ============================================================
# v13.1.0: DÉTERMINATION CREW/GUESTS (Principe "Le Serveur décide")
# ============================================================

def determine_crew_type(cadreur: str) -> tuple:
    """
    Détermine le crew_type (CREW ou GUESTS) à partir du cadreur.

    Logique (Le Serveur décide):
    1. Parse le cadreur (ex: "REMI-00" → name="REMI", number="00")
    2. Si number == "00" ou "0" ET name est un opérateur officiel → "CREW"
    3. Sinon → "GUESTS"

    Format cadreur PWA invité: "NOM-NN" (ex: "HERVE-42", "REMI-00")
    Format cadreur officiel (Agent macOS): "NOM" sans numéro

    Args:
        cadreur: Le cadreur envoyé par l'agent/PWA (ex: "HERVE-42" ou "REMI")

    Returns:
        tuple: (crew_type, clean_cadreur)
            - crew_type: "CREW" ou "GUESTS"
            - clean_cadreur: Le nom nettoyé (sans le numéro pour staff)
    """
    if not cadreur:
        return ("GUESTS", cadreur)

    cadreur = cadreur.strip().upper()

    # Tenter de parser le format "NOM-NN"
    if "-" in cadreur:
        parts = cadreur.rsplit("-", 1)  # Split sur le dernier "-"
        if len(parts) == 2:
            name_part, number_part = parts

            # Vérifier si c'est un numéro (0, 00, 01, etc.)
            if number_part.isdigit():
                # Numéro 00 ou 0 = potentiel staff officiel
                if number_part in ("0", "00"):
                    officials = get_operators()
                    officials_upper = [op.upper() for op in officials]

                    if name_part in officials_upper:
                        logger.info(f"✅ [SERVER_DECIDES] Cadreur '{cadreur}' → CREW "
                                   f"(numéro {number_part} + opérateur officiel '{name_part}')")
                        return ("CREW", name_part)
                    else:
                        logger.warning(f"⚠️ [SERVER_DECIDES] Cadreur '{cadreur}' → GUESTS "
                                      f"(numéro 00 mais '{name_part}' n'est PAS opérateur officiel)")
                        return ("GUESTS", cadreur)
                else:
                    # Numéro != 00 = invité avec numéro de course
                    logger.info(f"📋 [SERVER_DECIDES] Cadreur '{cadreur}' → GUESTS "
                               f"(numéro de course {number_part})")
                    return ("GUESTS", cadreur)

    # Pas de format "NOM-NN" → vérifier si c'est un opérateur officiel (Agent macOS)
    officials = get_operators()
    officials_upper = [op.upper() for op in officials]

    if cadreur in officials_upper:
        logger.info(f"✅ [SERVER_DECIDES] Cadreur '{cadreur}' → CREW (opérateur officiel, sans numéro)")
        return ("CREW", cadreur)

    # Ni format numéroté, ni opérateur officiel → GUESTS
    logger.info(f"📋 [SERVER_DECIDES] Cadreur '{cadreur}' → GUESTS (ni format numéroté, ni opérateur officiel)")
    return ("GUESTS", cadreur)


# Cache des uploads en cours (persisté en fichier pour survie au redémarrage)
UPLOADS_STATE_FILE = os.path.join(os.path.dirname(UPLOADS_DIR), ".uploads_state.json")


def _ensure_uploads_dir():
    """Crée le dossier temporaire des uploads si nécessaire."""
    if not os.path.exists(UPLOADS_DIR):
        try:
            makedirs_open(UPLOADS_DIR)
            logger.info(f"📁 Dossier uploads créé: {UPLOADS_DIR}")
        except Exception as e:
            logger.error(f"❌ Impossible de créer {UPLOADS_DIR}: {e}")
            raise


def _detect_source_folder_name(assembled_dir: str, upload_info: dict) -> str:
    """
    Détecte le nom du dossier source (carte SD) à partir des fichiers uploadés.

    Logique:
    1. Si les fichiers ont un webkitRelativePath (ex: "Untitled/DCIM/file.mov"),
       on extrait le premier composant ("Untitled")
    2. Sinon, on utilise "WebUpload" comme fallback
    """
    # Essayer de détecter depuis le manifest des fichiers
    files_manifest = upload_info.get("files_manifest", [])
    if files_manifest:
        first_file_path = files_manifest[0].get("path", "")
        # Si le chemin contient un /, le premier segment est le nom du dossier source
        if "/" in first_file_path:
            source_name = first_file_path.split("/")[0]
            if source_name and source_name not in (".", ".."):
                return source_name

    # Fallback: regarder ce qu'il y a dans assembled_dir
    if os.path.exists(assembled_dir):
        items = os.listdir(assembled_dir)
        # Filtrer les fichiers système
        items = [i for i in items if not i.startswith(".")]
        if items:
            # S'il y a un seul dossier, c'est probablement le dossier source
            if len(items) == 1 and os.path.isdir(os.path.join(assembled_dir, items[0])):
                return items[0]

    # Fallback final
    return "WebUpload"


def _get_source_content_path(assembled_dir: str) -> str:
    """
    Détermine le chemin du contenu à déplacer.

    Si assembled_dir contient un seul sous-dossier (le dossier source),
    on retourne ce sous-dossier. Sinon on retourne assembled_dir lui-même.
    """
    if not os.path.exists(assembled_dir):
        return assembled_dir

    items = os.listdir(assembled_dir)
    items = [i for i in items if not i.startswith(".")]

    # S'il y a un seul élément et c'est un dossier, on le retourne
    if len(items) == 1:
        single_item = os.path.join(assembled_dir, items[0])
        if os.path.isdir(single_item):
            return single_item

    # Sinon on retourne le dossier assembled lui-même
    return assembled_dir


def _move_ignore_hidden(src: str, dst: str) -> None:
    """
    Déplace un dossier en ignorant les fichiers/dossiers cachés (commençant par '.').

    v14.1: Utilise copytree + rmtree au lieu de shutil.move() pour éviter les erreurs
    "Directory not empty" causées par les fichiers .fuse_hidden créés par FUSE/Unraid
    lorsqu'un fichier est supprimé mais encore ouvert par un processus.

    Args:
        src: Chemin source à déplacer
        dst: Chemin destination
    """
    def ignore_hidden(directory, contents):
        """Retourne la liste des fichiers à ignorer (ceux commençant par '.')"""
        hidden = [c for c in contents if c.startswith('.')]
        if hidden:
            logger.debug(f"[MOVE] Ignoré dans {directory}: {hidden}")
        return hidden

    # Copier en ignorant les fichiers cachés
    shutil.copytree(src, dst, ignore=ignore_hidden, dirs_exist_ok=True)

    # v14.2: Appliquer permissions 777 sur tous les dossiers créés (robustesse SMB)
    try:
        os.chmod(dst, 0o777)
    except Exception:
        pass
    for root, dirs, files in os.walk(dst):
        for d in dirs:
            try:
                os.chmod(os.path.join(root, d), 0o777)
            except Exception:
                pass

    # Supprimer le source (ignore_errors=True pour les fichiers cachés restants)
    shutil.rmtree(src, ignore_errors=True)

    logger.info(f"📂 Déplacement réussi (fichiers cachés ignorés): {src} -> {dst}")


def _load_uploads_state() -> Dict[str, Any]:
    """Charge l'état des uploads depuis le fichier persistant."""
    if not os.path.exists(UPLOADS_STATE_FILE):
        return {"uploads": {}}
    try:
        with open(UPLOADS_STATE_FILE, 'r') as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"⚠️ Erreur lecture état uploads: {e}")
        return {"uploads": {}}


def _save_uploads_state(state: Dict[str, Any]):
    """Sauvegarde l'état des uploads."""
    try:
        with open(UPLOADS_STATE_FILE, 'w') as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde état uploads: {e}")


def _scan_assembled_folder(upload_id: str, completed_files_set: set) -> tuple:
    """
    v11.1.1: Scanne le dossier assembled/ pour obtenir la taille réelle des fichiers TERMINÉS.

    Cohérent avec l'agent macOS qui ne compte que les fichiers effectivement finis.
    Les fichiers en cours de transfert (chunks incomplets) ne sont PAS comptés.

    Args:
        upload_id: ID de l'upload
        completed_files_set: Set des chemins de fichiers terminés (depuis upload_info)

    Returns:
        (transferred_files: int, transferred_size: int)
    """
    from constants import IGNORED_DIRS, IGNORED_FILES, IGNORED_PREFIXES

    assembled_dir = os.path.join(UPLOADS_DIR, upload_id, "assembled")

    if not os.path.exists(assembled_dir):
        return 0, 0

    transferred_files = 0
    transferred_size = 0

    try:
        for root, dirs, files in os.walk(assembled_dir):
            # Exclure les dossiers système
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]

            for fname in files:
                # Exclure les fichiers système
                if fname in IGNORED_FILES:
                    continue
                skip = False
                for prefix in IGNORED_PREFIXES:
                    if fname.startswith(prefix):
                        skip = True
                        break
                if skip:
                    continue

                # Calculer le chemin relatif pour vérifier si le fichier est terminé
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, assembled_dir)

                # v11.1.1: Ne compter QUE les fichiers terminés (cohérent avec agent macOS)
                if rel_path in completed_files_set:
                    try:
                        transferred_files += 1
                        transferred_size += os.path.getsize(full_path)
                    except (OSError, IOError):
                        pass
    except Exception as e:
        logger.warning(f"⚠️ Erreur scan assembled/ pour {upload_id}: {e}")

    return transferred_files, transferred_size


def _update_job_progress(upload_id: str):
    """
    Met à jour la progression du job dans tasks.json (v10.10).
    Appelé périodiquement par receive_chunk() et complete_file().

    v11.1.1: Ajout transferred_files/transferred_size depuis scan réel du dossier assembled/
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            return

        job_id = upload_info.get("job_id")
        if not job_id:
            return

        # Calculer la progression totale
        total_size = upload_info.get("total_size", 1)
        completed_files_set = set(upload_info.get("completed_files", []))
        files_manifest = upload_info.get("files_manifest", [])
        manifest_by_path = {f.get("path"): f for f in files_manifest}

        # Bytes des fichiers terminés (pour calcul progression)
        received_bytes = 0
        for completed_path in completed_files_set:
            file_info = manifest_by_path.get(completed_path, {})
            received_bytes += file_info.get("size", 0)

        # Bytes des fichiers en cours (via chunks) - pour affichage progression
        for file_path, chunks in upload_info.get("received_chunks", {}).items():
            if file_path not in completed_files_set:
                received_bytes += len(chunks) * CHUNK_SIZE_DEFAULT

        received_bytes = min(received_bytes, total_size)
        progress = int((received_bytes / total_size) * 100) if total_size > 0 else 0
        progress = min(progress, 99)  # Jamais 100% tant que pas terminé

        # v11.1.1: Scanner le dossier assembled/ pour obtenir la taille RÉELLE des fichiers terminés
        # Cohérent avec l'agent macOS qui scanne le dossier destination
        real_transferred_files, real_transferred_size = _scan_assembled_folder(upload_id, completed_files_set)

        # Mettre à jour le job dans tasks.json
        # v10.12.1: Ne pas écraser speed si la PWA l'a déjà envoyée
        # La PWA envoie la vitesse réelle via update-status, on ne veut pas l'écraser
        update_job_status(job_id, {
            "progress": progress,
            "completed_files": len(completed_files_set),
            "transferred_files": real_transferred_files,  # v11.1.1: Fichiers réellement terminés
            "transferred_size": real_transferred_size      # v11.1.1: Taille réelle sur disque
            # speed: supprimé - géré par la PWA via syncStatusToServer()
        })


def _get_job_command(upload_id: str) -> Optional[str]:
    """
    Récupère la commande en attente pour un upload (v10.10).
    Retourne: 'PAUSE', 'RESUME', 'CANCEL' ou None
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            return None

        job_id = upload_info.get("job_id")
        if not job_id:
            return None

        job = get_job(job_id)
        if not job:
            return None

        return job.get("command")


# ============================================================
# FONCTIONS PUBLIQUES (appelées par les endpoints)
# ============================================================

def init_upload(
    project_name: str,
    cadreur: str,
    camera: str,
    shoot_date: str,
    total_files: int,
    total_size: int,
    client_id: str,
    files_manifest: List[Dict[str, Any]],
    token_name: str = "Anonyme",
    token_role: str = "team",
    device_id: str = None,
    local_ip: str = None,
    session_id: str = None,
    signature: str = None  # v11.3.5: Signature carte pour détection RESUMABLE
) -> Dict[str, Any]:
    """
    Initialise un nouvel upload multi-fichiers.

    Args:
        project_name: Nom du projet
        cadreur: Nom du cadreur
        camera: Type de caméra
        shoot_date: Date de tournage (YYYY-MM-DD)
        total_files: Nombre total de fichiers
        total_size: Taille totale en bytes
        client_id: Identifiant unique du client (navigateur)
        files_manifest: Liste des fichiers avec leurs métadonnées
            [{"path": "relative/path.mov", "size": 12345, "xxhash64": "abc123"}, ...]
        token_name: Nom de l'utilisateur (depuis token API) pour affichage dashboard
        token_role: v11.1 - Role de l'utilisateur (team, admin, etc.)
        device_id: v10.14 - Fingerprint du device pour identification/blocage
        local_ip: v10.14 - IP locale du device pour identification/blocage
        session_id: v10.14 - ID de session navigateur

    Returns:
        {"upload_id": "...", "chunk_size": 10485760, "status": "initialized"}
    """
    _ensure_uploads_dir()

    # v11.5.3: Valider et normaliser le project_name (principe "Le Serveur décide")
    # Le serveur ne fait pas confiance à ce que l'agent envoie - il valide/corrige
    validated_project_name = validate_project_name(project_name)

    # v13.1.0: Déterminer CREW ou GUESTS selon le cadreur (principe "Le Serveur décide")
    # Parse "NOM-00" → CREW si opérateur officiel, sinon GUESTS
    crew_type, validated_cadreur = determine_crew_type(cadreur)

    # v10.14: Vérifier si le device est bloqué
    blocked, block_info = is_device_blocked(device_id, local_ip)
    if blocked:
        logger.warning(f"🚫 Upload refusé - Device bloqué: {device_id} | IP: {local_ip}")
        raise ValueError("Vous êtes temporairement bloqué par un administrateur")

    # API-M03: Verifier la limite d'uploads concurrents
    # FIX: Ne compter que les uploads VRAIMENT actifs (activite < 5 minutes)
    # Les uploads deconnectes ou abandonnes ne doivent pas bloquer les nouveaux
    with _uploads_lock:
        state = _load_uploads_state()
        now = time.time()
        active_timeout = 300  # 5 minutes d'inactivite = considere comme abandonne

        active_uploads = sum(1 for u in state.get("uploads", {}).values()
                           if u.get("status") not in ["completed", "error"]
                           and (now - u.get("updated_at", 0)) < active_timeout)

        if active_uploads >= MAX_CONCURRENT_UPLOADS:
            raise ValueError(f"Limite d'uploads actifs atteinte ({MAX_CONCURRENT_UPLOADS}). Reessayez dans quelques minutes.")

    # Vérifier la limite de taille
    max_bytes = MAX_UPLOAD_SIZE_GB * 1024 * 1024 * 1024
    if total_size > max_bytes:
        raise ValueError(f"Taille totale ({total_size} bytes) dépasse la limite de {MAX_UPLOAD_SIZE_GB}GB")

    upload_id = f"upl_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    upload_dir = os.path.join(UPLOADS_DIR, upload_id)

    try:
        makedirs_open(upload_dir)
        # Note: Le dossier "assembled" sera créé par receive_chunk() lors du premier chunk
        # Plus besoin du dossier "chunks" grâce à l'écriture directe (v10.8)
    except Exception as e:
        logger.error(f"❌ Impossible de créer dossier upload {upload_id}: {e}")
        raise

    # Construire le chemin de destination finale (même logique que l'agent Python)
    # Format: {DATA_MOUNT}/{PROJECT}/RUSHES/{DATE}/{CREW_TYPE}/{CADREUR}/{CARD_NAME}_{IDX}_{CAM}_{CADREUR}_{DATE}
    # v11.5.3: Utilise validated_project_name (pas la valeur client)
    # v12.1: Utilise paths.build_destination_path() pour chemins uniformes
    # v13.1.0: crew_type déterminé par determine_crew_type() (Le Serveur décide)
    dest_base = paths.build_destination_path(validated_project_name, shoot_date, validated_cadreur, crew_type=crew_type)

    # Générer un job_id pour tasks.json (v10.10)
    job_id = f"job_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    now = time.time()

    upload_info = {
        "upload_id": upload_id,
        "job_id": job_id,  # v10.10 - Lien vers tasks.json
        "project_name": validated_project_name,  # v11.5.3: Utilise la valeur validée
        "cadreur": validated_cadreur,  # v13.1.0: Utilise le cadreur nettoyé par determine_crew_type()
        "crew_type": crew_type,  # v13.1.0: CREW ou GUESTS (Le Serveur décide)
        "camera": camera,
        "shoot_date": shoot_date,
        "total_files": total_files,
        "total_size": total_size,
        "client_id": client_id,
        "token_name": token_name,  # v10.9 - Nom utilisateur pour affichage dashboard
        "token_role": token_role,  # v11.1 - Role utilisateur pour sessions actives
        # v10.14 - Identification device pour traçabilité et blocage
        "device_id": device_id,
        "local_ip": local_ip,
        "session_id": session_id,
        "files_manifest": files_manifest,
        "destination_base": dest_base,
        "status": "initialized",
        "created_at": now,
        "updated_at": now,
        "received_chunks": {},  # {file_path: [chunk_indices]}
        "completed_files": [],
        "errors": []
    }

    with _uploads_lock:
        state = _load_uploads_state()
        state["uploads"][upload_id] = upload_info
        _save_uploads_state(state)

    # =========================================================================
    # v10.10 - Créer le job IMMÉDIATEMENT dans tasks.json
    # =========================================================================
    # Cela permet:
    # 1. Le dashboard voit la tâche dès le début (comme l'agent macOS)
    # 2. Le dashboard peut envoyer des ordres (PAUSE, CANCEL) via le job
    # 3. L'agent PWA poll le job pour recevoir les ordres
    # 4. La reprise fonctionne via tasks.json (source unique de vérité)
    # =========================================================================
    job_data = {
        "id": job_id,
        "upload_id": upload_id,  # Lien vers uploads_state.json pour les chunks
        "project_name": validated_project_name,  # v11.5.3: Utilise la valeur validée
        "cadreur": cadreur,
        "camera": camera,
        "shoot_date": shoot_date,
        "status": "RUNNING",
        "progress": 0,
        "speed": "Démarrage...",
        "eta": "",
        "source": "Agent Web",
        "agent_id": token_name,
        # v10.14 - Identification device pour traçabilité et blocage
        "device_id": device_id,
        "local_ip": local_ip,
        "session_id": session_id,
        "drive_mountpoint": "Agent Web",
        "destination_path": dest_base,
        "final_path": "",
        "signature": signature or "",  # v11.3.5: Enregistrée dès le début pour RESUMABLE
        "error_message": "",
        "verification_progress": 0,
        "command": None,  # v10.10 - Ordres: PAUSE, RESUME, CANCEL
        "total_files": total_files,
        "total_size": total_size,
        "completed_files": 0,
        "created_at": now,
        "updated_at": now,
        "_pwa_upload": True  # Marqueur pour identifier les uploads PWA
    }

    add_new_job(job_data)

    # v12.8.0: Enregistrer dans le cache d'activité pour éviter I/O JSON sur update-status
    _register_upload_activity(upload_id, job_id)

    logger.info(f"🆕 Upload initialisé: {upload_id} / Job: {job_id} ({total_files} fichiers, {total_size / (1024**3):.2f} GB)")

    return {
        "upload_id": upload_id,
        "job_id": job_id,  # v10.10 - Retourner aussi le job_id
        "chunk_size": CHUNK_SIZE_DEFAULT,
        "status": "initialized",
        "destination_base": dest_base
    }


def receive_chunk(
    upload_id: str,
    file_path: str,
    chunk_index: int,
    total_chunks: int,
    chunk_data: bytes,
    chunk_hash: Optional[str] = None
) -> Dict[str, Any]:
    """
    Reçoit un chunk de fichier - ÉCRITURE DIRECTE dans le fichier final.

    OPTIMISATION v10.8:
    Au lieu de créer des milliers de petits fichiers chunks puis les assembler,
    on écrit directement à la bonne position dans le fichier final.
    Cela élimine complètement l'étape d'assemblage qui prenait plusieurs minutes.

    Args:
        upload_id: ID de l'upload
        file_path: Chemin relatif du fichier dans l'upload
        chunk_index: Index du chunk (0-based)
        total_chunks: Nombre total de chunks pour ce fichier
        chunk_data: Données binaires du chunk
        chunk_hash: Hash xxhash64 du chunk (optionnel, pour vérification)

    Returns:
        {"status": "received", "chunk_index": N, "file_progress": X%}
    """
    upload_dir = os.path.join(UPLOADS_DIR, upload_id)

    if not os.path.exists(upload_dir):
        raise ValueError(f"Upload {upload_id} introuvable")

    # Vérifier le hash du chunk si fourni
    if chunk_hash:
        computed_hash = xxhash.xxh64(chunk_data).hexdigest()
        if computed_hash != chunk_hash:
            raise ValueError(f"Hash chunk invalide: attendu {chunk_hash}, reçu {computed_hash}")

    # =========================================================================
    # SEC-01: Protection renforcée contre les attaques path traversal
    # =========================================================================
    # Étape 1: Décoder les URL encodées (%2e%2e → ..)
    import urllib.parse
    decoded_path = urllib.parse.unquote(file_path)

    # Étape 2: Normaliser le chemin
    safe_file_path = os.path.normpath(decoded_path).lstrip("/")

    # Étape 3: Vérifier chaque composant du chemin pour ".."
    path_components = safe_file_path.split(os.sep)
    if ".." in path_components or safe_file_path.startswith(".."):
        logger.warning(f"🚨 SEC-01: Path traversal détecté: {file_path}")
        raise ValueError(f"Path traversal détecté dans file_path")

    # Étape 4: Vérifier caractères dangereux
    dangerous_chars = ['\x00', '\n', '\r']  # Null byte, newlines
    if any(c in decoded_path for c in dangerous_chars):
        logger.warning(f"🚨 SEC-01: Caractères dangereux dans path: {repr(file_path)}")
        raise ValueError("Caractères invalides dans le chemin du fichier")

    # =========================================================================
    # ÉCRITURE DIRECTE dans le fichier final (optimisation v10.8)
    # =========================================================================
    # Au lieu de: chunks/file_chunk_000000, chunks/file_chunk_000001, ...
    # On écrit directement dans: assembled/RUSHS/fichier.mp4 à la position correcte
    # =========================================================================

    assembled_dir = os.path.join(upload_dir, "assembled")
    target_file = os.path.join(assembled_dir, safe_file_path)

    # SEC-01 Étape 5: Vérifier que le chemin résolu reste dans assembled_dir
    resolved_target = os.path.abspath(target_file)
    resolved_base = os.path.abspath(assembled_dir)
    if not resolved_target.startswith(resolved_base + os.sep) and resolved_target != resolved_base:
        logger.warning(f"🚨 SEC-01: Path escape detected: {file_path} -> {resolved_target}")
        raise ValueError("Le chemin du fichier tente de sortir du dossier autorisé")

    makedirs_open(os.path.dirname(target_file))

    # DATA-01: Calculer la position d'ecriture de maniere robuste
    # La position est basee sur l'index * taille de chunk standard
    # Le dernier chunk peut etre plus petit mais sera ecrit a la bonne position
    chunk_size = len(chunk_data)
    write_position = chunk_index * CHUNK_SIZE_DEFAULT

    # Verification de coherence: le chunk ne doit pas etre vide (sauf si c'est intentionnel)
    if chunk_size == 0:
        logger.warning(f"⚠️ DATA-01: Chunk vide recu pour {file_path} index {chunk_index}")

    # SEC: Écriture avec lock par fichier pour éviter les race conditions
    # Chaque fichier a son propre lock pour permettre uploads parallèles de fichiers différents
    file_lock_key = f"{upload_id}_{safe_file_path}"
    file_lock = _get_file_lock(file_lock_key)

    try:
        # Acquérir le lock pour ce fichier spécifique
        with file_lock:
            # Utiliser os.open avec O_CREAT pour création atomique
            # Évite le TOCTOU (time-of-check-time-of-use) entre exists() et open()
            flags = os.O_RDWR | os.O_CREAT
            fd = os.open(target_file, flags, 0o644)

            try:
                with os.fdopen(fd, 'r+b') as f:
                    f.seek(write_position)
                    bytes_written = f.write(chunk_data)

                    # DATA-01: Verifier que tous les bytes ont ete ecrits
                    if bytes_written != chunk_size:
                        logger.error(f"❌ DATA-01: Ecriture incomplete: {bytes_written}/{chunk_size} bytes pour {file_path}")
                        raise IOError(f"Ecriture incomplete: {bytes_written}/{chunk_size} bytes")
            except Exception as e:
                # v12.8.0: Logger l'erreur avant re-raise
                # fd est fermé par fdopen, pas besoin de os.close(fd) ici
                logger.debug(f"Erreur dans bloc fdopen pour {file_path}: {e}")
                raise

    except Exception as e:
        logger.error(f"❌ Erreur écriture chunk {chunk_index} pour {file_path}: {e}")
        raise

    # Mettre à jour l'état
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            raise ValueError(f"Upload {upload_id} non trouvé dans l'état")

        # Tracker les chunks reçus pour ce fichier
        if safe_file_path not in upload_info["received_chunks"]:
            upload_info["received_chunks"][safe_file_path] = []

        if chunk_index not in upload_info["received_chunks"][safe_file_path]:
            upload_info["received_chunks"][safe_file_path].append(chunk_index)

        upload_info["updated_at"] = time.time()

        # Calculer la progression du fichier
        received_count = len(upload_info["received_chunks"][safe_file_path])
        file_progress = int((received_count / total_chunks) * 100) if total_chunks > 0 else 0

        _save_uploads_state(state)

    # Log moins fréquent pour gros fichiers
    if chunk_index == 0 or chunk_index == total_chunks - 1 or chunk_index % 100 == 0:
        logger.debug(f"📦 Chunk écrit directement: {upload_id}/{safe_file_path} [{chunk_index + 1}/{total_chunks}]")

    # =========================================================================
    # v10.10 - Mettre à jour la progression dans tasks.json (toutes les 10 chunks)
    # =========================================================================
    if chunk_index % 10 == 0 or chunk_index == total_chunks - 1:
        _update_job_progress(upload_id)

    return {
        "status": "received",
        "chunk_index": chunk_index,
        "file_progress": file_progress,
        "chunks_received": received_count,
        "total_chunks": total_chunks
    }


def complete_file(
    upload_id: str,
    file_path: str,
    total_chunks: int,
    expected_hash: str,
    expected_size: int
) -> Dict[str, Any]:
    """
    Finalise un fichier - VÉRIFICATION SIMPLE (plus d'assemblage nécessaire).

    OPTIMISATION v10.8:
    Les chunks sont maintenant écrits directement dans le fichier final via receive_chunk().
    Cette fonction vérifie simplement que le fichier est complet et intègre.
    Plus d'assemblage = plus de freeze à 92% !

    Args:
        upload_id: ID de l'upload
        file_path: Chemin relatif du fichier
        total_chunks: Nombre total de chunks
        expected_hash: Hash xxhash64 attendu du fichier complet
        expected_size: Taille attendue en bytes

    Returns:
        {"status": "completed"|"error", "file_path": "...", "verified": True|False}
    """
    upload_dir = os.path.join(UPLOADS_DIR, upload_id)
    # SEC-01: Protection renforcée contre path traversal
    safe_file_path = os.path.normpath(file_path).lstrip("/")
    if safe_file_path.startswith("..") or "/../" in safe_file_path:
        raise ValueError(f"Path traversal détecté dans file_path: {file_path}")

    # Vérifier que tous les chunks ont été reçus
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            raise ValueError(f"Upload {upload_id} non trouvé")

        received = upload_info["received_chunks"].get(safe_file_path, [])
        if len(received) < total_chunks:
            missing = set(range(total_chunks)) - set(received)
            return {
                "status": "incomplete",
                "file_path": file_path,
                "missing_chunks": list(missing)[:20],
                "missing_count": len(missing)
            }

    # Le fichier a été écrit directement dans assembled/ par receive_chunk()
    assembled_dir = os.path.join(upload_dir, "assembled")
    assembled_file_path = os.path.join(assembled_dir, safe_file_path)

    # =========================================================================
    # VÉRIFICATION SIMPLE (plus d'assemblage nécessaire)
    # =========================================================================
    # Grâce à l'écriture directe dans receive_chunk(), le fichier est déjà
    # complet. On vérifie juste la taille et optionnellement le hash.
    # =========================================================================

    try:
        start_time = time.time()

        # Vérifier que le fichier existe
        if not os.path.exists(assembled_file_path):
            raise ValueError(f"Fichier assemblé introuvable: {assembled_file_path}")

        # Vérifier la taille
        total_bytes = os.path.getsize(assembled_file_path)
        size_match = total_bytes == expected_size

        if not size_match:
            logger.error(f"❌ Taille incorrecte pour {file_path}: "
                        f"obtenu {total_bytes}, attendu {expected_size}")

        # =========================================================================
        # VERIFICATION QUICK HASH (v10.9 - compatible agent macOS)
        # =========================================================================
        # Le client envoie un quick_hash (premier Mo + dernier Mo pour fichiers > 50 Mo)
        # ou "skipped_small_file" pour les petits fichiers.
        # C'est BEAUCOUP plus rapide que le hash complet (~0.1s vs ~30s pour 25 Go)
        # =========================================================================
        hash_start = time.time()

        # Cas spécial: petits fichiers (< 50 Mo) - pas de hash, juste taille
        # v10.17.15: Accepter aussi "small_XXX" (format PWA v10.17.12+)
        if expected_hash == "skipped_small_file" or expected_hash.startswith("small_"):
            # Pour les petits fichiers, on fait confiance à la taille (+ mtime côté client)
            # C'est intentionnel: ces fichiers sont peu importants et le hash complet serait trop lent
            computed_hash = expected_hash  # Retourner le même pour cohérence
            hash_mode = "size_only"
            hash_match = True  # Pas de hash à comparer
        else:
            # Quick Hash v1 (identique aux clients PWA et macOS):
            # - Premier Mo + Dernier Mo pour fichiers > 50 Mo
            # - Couvre ~90%+ des cas de corruption réels (début/fin du fichier)
            # - BEAUCOUP plus rapide qu'un hash complet (~0.1s vs ~30s pour 25 Go)
            # - Aucun hash complet n'est fait - c'est voulu pour la performance
            hasher = xxhash.xxh64()
            with open(assembled_file_path, 'rb') as f:
                # Premier Mo
                first_chunk = f.read(QUICK_HASH_SAMPLE_SIZE)
                hasher.update(first_chunk)

                # Dernier Mo (si fichier assez grand)
                if total_bytes > QUICK_HASH_SAMPLE_SIZE:
                    f.seek(max(0, total_bytes - QUICK_HASH_SAMPLE_SIZE))
                    last_chunk = f.read(QUICK_HASH_SAMPLE_SIZE)
                    hasher.update(last_chunk)

            computed_hash = hasher.hexdigest()
            hash_mode = "quick_v1"

            # Normaliser les hash pour comparaison (enlever les zéros de padding)
            def normalize_hash(h):
                return h.lstrip('0') or '0'

            hash_match = normalize_hash(computed_hash) == normalize_hash(expected_hash)

        elapsed_hash = time.time() - hash_start
        elapsed_total = time.time() - start_time

        verified = hash_match and size_match

        logger.info(f"📦 Vérification terminée: {file_path}")
        logger.info(f"   - Taille: {total_bytes / (1024**3):.2f} GB (match: {size_match})")
        logger.info(f"   - Hash ({hash_mode}): {elapsed_hash:.3f}s (match: {hash_match})")
        logger.info(f"   - Total: {elapsed_total:.3f}s")

        if not verified:
            logger.error(f"❌ Vérification échouée pour {file_path}: "
                        f"hash={computed_hash} (attendu {expected_hash}), "
                        f"size={total_bytes} (attendu {expected_size})")

        # Mettre à jour l'état
        with _uploads_lock:
            state = _load_uploads_state()
            upload_info = state["uploads"].get(upload_id)
            if upload_info:
                if verified:
                    upload_info["completed_files"].append(safe_file_path)
                else:
                    upload_info["errors"].append(f"Vérification échouée: {file_path}")
                upload_info["updated_at"] = time.time()
                _save_uploads_state(state)

        logger.info(f"{'✅' if verified else '❌'} Fichier {'vérifié' if verified else 'ERREUR'}: {upload_id}/{file_path}")

        # SEC: Libérer le lock du fichier maintenant qu'il est complet
        file_lock_key = f"{upload_id}_{safe_file_path}"
        _release_file_lock(file_lock_key)

        return {
            "status": "completed" if verified else "error",
            "file_path": file_path,
            "verified": verified,
            "size": total_bytes,
            "hash": computed_hash
        }

    except Exception as e:
        logger.error(f"❌ Erreur vérification {file_path}: {e}")
        # SEC: Libérer le lock même en cas d'erreur
        file_lock_key = f"{upload_id}_{safe_file_path}"
        _release_file_lock(file_lock_key)
        return {
            "status": "error",
            "file_path": file_path,
            "error": str(e)
        }


def complete_upload(upload_id: str) -> Dict[str, Any]:
    """
    Finalise l'upload complet : déplace vers destination finale et crée le job.

    Returns:
        {"status": "success"|"error", "job_id": "...", "final_path": "..."}
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            raise ValueError(f"Upload {upload_id} non trouvé")

    # Vérifier que tous les fichiers sont complétés
    total_files = upload_info["total_files"]
    completed_files = len(upload_info["completed_files"])

    if completed_files < total_files:
        return {
            "status": "incomplete",
            "message": f"Seulement {completed_files}/{total_files} fichiers complétés",
            "completed": completed_files,
            "total": total_files
        }

    # Construire le chemin final
    project_name = upload_info["project_name"]
    cadreur = upload_info["cadreur"]
    camera = upload_info["camera"]
    shoot_date = upload_info["shoot_date"]
    crew_type = upload_info.get("crew_type", "GUESTS")  # v13.1.0: CREW ou GUESTS

    # Chemin du dossier assemblé
    assembled_dir = os.path.join(UPLOADS_DIR, upload_id, "assembled")

    # Déterminer le nom du dossier source (nom de la carte/dossier uploadé)
    # Les fichiers sont dans assembled_dir, on cherche le premier dossier racine
    source_folder_name = _detect_source_folder_name(assembled_dir, upload_info)

    # Nettoyer le nom du dossier source (enlever " 1", " 2" etc. ajoutés par macOS)
    match = re.match(r"^(.*?) \d+$", source_folder_name)
    clean_source_name = match.group(1) if match else source_folder_name

    # Trouver le prochain index disponible pour éviter les conflits
    # Format: {NomCarte}_{IDX}_{CAM}_{CADREUR}_{DATE}
    # v13.1.0: crew_type dynamique (CREW ou GUESTS selon le cadreur)
    dest_base_real = os.path.join(NAS_ROOT_MOUNT_POINT, project_name, "RUSHES", shoot_date, crew_type, cadreur)
    makedirs_open(dest_base_real)

    # Chercher le prochain index libre (même logique que l'agent Python)
    index = 1
    while True:
        folder_name = f"{clean_source_name}_{index:02d}_{camera}_{cadreur}_{shoot_date}"
        final_path_real = os.path.join(dest_base_real, folder_name)
        if not os.path.exists(final_path_real):
            break
        index += 1
        if index > 999:  # Sécurité anti-boucle infinie
            raise ValueError(f"Trop de dossiers existants pour {clean_source_name}")

    # v12.1: Utilise paths.build_final_path() pour chemins uniformes (plus de /nas/)
    # v13.1.0: crew_type dynamique (CREW ou GUESTS selon le cadreur)
    final_path_ui = paths.build_final_path(project_name, shoot_date, cadreur, folder_name, crew_type=crew_type)

    # Déplacer les fichiers assemblés vers la destination finale
    # On doit gérer 2 cas:
    # 1. Les fichiers sont dans un sous-dossier (ex: assembled/Untitled/...)
    # 2. Les fichiers sont directement dans assembled/ (ex: assembled/file1.mov)
    #
    # v14.1: Utilise _move_ignore_hidden() au lieu de shutil.move() pour éviter
    # les erreurs "Directory not empty" causées par les fichiers .fuse_hidden

    try:
        source_content_path = _get_source_content_path(assembled_dir)
        _move_ignore_hidden(source_content_path, final_path_real)
    except Exception as e:
        logger.error(f"❌ Erreur déplacement fichiers: {e}")
        return {
            "status": "error",
            "error": f"Erreur déplacement: {e}"
        }

    # =========================================================================
    # v10.10 - Utiliser le job_id créé dans init_upload() (plus de duplication!)
    # =========================================================================
    job_id = upload_info.get("job_id")
    if not job_id:
        # Fallback pour anciens uploads sans job_id
        job_id = f"job_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        logger.warning(f"⚠️ Upload {upload_id} sans job_id, création d'un nouveau: {job_id}")

    # Calculer la signature (pour compatibilité doublon)
    signature = f"{upload_info['total_size']}_{xxhash.xxh64(upload_id.encode()).hexdigest()}"

    # =========================================================================
    # v12.1: Vérification finale avec Quick Hash/Manifest (IDENTIQUE agent macOS)
    # Utilise verify_integrity_task() de jobs_verify.py - même logique exacte
    # =========================================================================

    # Mettre à jour le job avec le chemin final avant vérification
    update_job_status(job_id, {
        "status": "VERIFYING_SERVER",
        "progress": 100,
        "speed": "Vérification...",
        "signature": signature,
        "destination_path": final_path_ui,
        "final_path": final_path_ui,
        "verification_progress": 0,
        "completed_files": total_files,
        "command": None
    })

    # Construire le manifest au format attendu par verify_integrity_task
    # Le format est identique à celui de l'agent macOS
    files_manifest = upload_info.get("files_manifest", [])

    # Ajuster les chemins du manifest pour supprimer le préfixe racine
    # La PWA envoie des chemins comme "Untitled 1/PRIVATE/M4ROOT/CLIP/file.mp4"
    # mais les fichiers sont déplacés sans ce préfixe (juste "PRIVATE/M4ROOT/CLIP/file.mp4")
    # car _get_source_content_path() retourne le contenu du sous-dossier, pas le dossier lui-même
    adjusted_files = []
    for f in files_manifest:
        f_copy = dict(f)
        path = f_copy.get("path", "")
        # Supprimer le préfixe racine si présent (ex: "Untitled 1/" -> "")
        if path.startswith(source_folder_name + "/"):
            f_copy["path"] = path[len(source_folder_name) + 1:]
        adjusted_files.append(f_copy)

    manifest = {
        "source_mountpoint": "Agent Web",
        "files": adjusted_files
    }

    logger.info(f"🔍 Lancement vérification finale PWA: {len(files_manifest)} fichiers pour job {job_id}")

    # Lancer la vérification dans un thread (comme pour agent macOS)
    # La fonction verify_integrity_task met à jour le statut du job en VERIFIED_OK ou CORRUPTED
    verification_thread = threading.Thread(
        target=verify_integrity_task,
        args=(job_id, manifest),
        daemon=True
    )
    verification_thread.start()

    # Mettre à jour l'état de l'upload
    with _uploads_lock:
        state = _load_uploads_state()
        if upload_id in state["uploads"]:
            state["uploads"][upload_id]["status"] = "verifying"
            state["uploads"][upload_id]["final_path"] = final_path_ui
            _save_uploads_state(state)

    # Préparer les données pour la réponse
    token_name = upload_info.get("token_name", "Anonyme")
    job_data = {
        "id": job_id,
        "upload_id": upload_id,
        "source": "Agent Web",
        "agent_id": token_name,
        "project_name": project_name,
        "cadreur": cadreur,
        "camera": camera,
        "shoot_date": shoot_date,
        "status": "VERIFYING_SERVER",
        "progress": 100,
        "final_path": final_path_ui
    }

    # Nettoyer le dossier temporaire (les fichiers sont déjà déplacés)
    upload_temp_dir = os.path.join(UPLOADS_DIR, upload_id)
    if os.path.exists(upload_temp_dir):
        shutil.rmtree(upload_temp_dir, ignore_errors=True)
        logger.info(f"🧹 Dossier temporaire nettoyé: {upload_temp_dir}")

    logger.info(f"✅ Upload terminé, vérification en cours: {upload_id} -> Job {job_id} -> {final_path_ui}")

    return {
        "status": "success",
        "job_id": job_id,
        "job_data": job_data,
        "final_path": final_path_ui,
        "message": "Vérification en cours..."
    }


def get_upload_status(upload_id: str) -> Dict[str, Any]:
    """
    Récupère le statut d'un upload en cours.
    v10.10: Inclut maintenant job_id et command pour le polling.
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            return {"status": "not_found", "upload_id": upload_id}

        # Calculer la progression globale
        total_files = upload_info["total_files"]
        completed_files = len(upload_info["completed_files"])

        # Estimer la progression des fichiers en cours
        in_progress_files = 0
        for file_path, chunks in upload_info["received_chunks"].items():
            if file_path not in upload_info["completed_files"]:
                in_progress_files += len(chunks)

        # v10.10 - Récupérer la commande depuis le job dans tasks.json
        job_id = upload_info.get("job_id")
        command = None
        job_status = None
        if job_id:
            job = get_job(job_id)
            if job:
                command = job.get("command")
                job_status = job.get("status")

        return {
            "status": upload_info["status"],
            "upload_id": upload_id,
            "job_id": job_id,  # v10.10
            "job_status": job_status,  # v10.10 - Statut du job dans tasks.json
            "command": command,  # v10.10 - Ordre en attente (PAUSE, RESUME, CANCEL)
            "total_files": total_files,
            # v10.15.1: Retourner la liste complète pour que la PWA puisse l'utiliser
            "completed_files": upload_info["completed_files"],  # Liste des chemins
            "completed_count": completed_files,  # Nombre pour affichage rapide
            "progress_percent": int((completed_files / total_files) * 100) if total_files > 0 else 0,
            "errors": upload_info.get("errors", []),
            "created_at": upload_info["created_at"],
            "updated_at": upload_info["updated_at"]
        }


def acknowledge_command(upload_id: str) -> bool:
    """
    Acquitte une commande reçue (la supprime du job) - v10.10.
    Appelé par la PWA après avoir traité un ordre (PAUSE, CANCEL, etc.)
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            logger.warning(f"ack-command: upload {upload_id} introuvable")
            return False

        job_id = upload_info.get("job_id")
        if not job_id:
            logger.warning(f"ack-command: pas de job_id pour upload {upload_id}")
            return False

        # v11.5.4: Effacer la commande avec log
        logger.info(f"✅ ack-command: effacement commande pour job {job_id}")
        update_job_status(job_id, {"command": None})
        return True


def update_job_from_pwa(
    upload_id: str,
    status: str,
    progress: int = None,
    speed: str = None,
    eta: str = None
) -> bool:
    """
    Met à jour le statut du job depuis la PWA (PAUSED, RUNNING, etc.) - v10.10.
    v10.12.1: Ajout speed et eta pour affichage dans le dashboard.

    v12.8.0: OPTIMISATION - Utilise le cache mémoire au lieu du JSON I/O
    Élimine le goulot d'étranglement qui causait la déconnexion de l'agent macOS
    sous charge (bursts de requêtes PWA saturant le lock global).

    Args:
        upload_id: ID de l'upload
        status: Statut (RUNNING, PAUSED, CANCELLED)
        progress: Pourcentage de progression (0-100)
        speed: Vitesse formatée (ex: "125.5 MB/s")
        eta: Temps restant estimé (ex: "05:23")
    """
    # v12.8.0: Utiliser le cache d'activité au lieu du JSON I/O
    # Cela évite d'acquérir _uploads_lock et de faire des lectures/écritures disque
    job_id = _get_job_id_for_upload(upload_id)
    if not job_id:
        return False

    # Mettre à jour le timestamp d'activité dans le cache (pas le JSON)
    _update_upload_activity(upload_id)

    # Construire les updates pour le job
    updates = {"status": status}
    if progress is not None:
        updates["progress"] = progress
    if speed is not None:
        updates["speed"] = speed
    if eta is not None:
        updates["eta"] = eta

    # update_job_status utilise déjà ProgressCacheManager (pas d'I/O bloquant)
    update_job_status(job_id, updates)
    return True


def resume_upload(upload_id: str, token_name: str) -> Dict[str, Any]:
    """
    v10.12 - Reprend un upload existant au lieu d'en créer un nouveau.

    Appelé quand la PWA détecte un upload interrompu et que l'utilisateur
    veut le reprendre. Réutilise le job_id existant au lieu d'en créer un nouveau.

    Args:
        upload_id: ID de l'upload à reprendre
        token_name: Nom du token de l'utilisateur (pour vérification)

    Returns:
        {
            "status": "resumable" | "not_found" | "completed" | "expired",
            "upload_id": str,
            "job_id": str,
            "current_file_index": int,  # Index du prochain fichier à uploader
            "completed_files": [...],   # Liste des fichiers déjà complétés
            "total_files": int,
            "progress": int,
            "chunk_size": int
        }
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            logger.warning(f"Resume demandé pour upload inexistant: {upload_id}")
            return {"status": "not_found", "upload_id": upload_id}

        # Vérifier si l'upload est déjà terminé
        if upload_info.get("status") == "completed":
            return {"status": "completed", "upload_id": upload_id}

        # Vérifier si l'upload a expiré (> 24h)
        age = time.time() - upload_info.get("created_at", 0)
        if age > UPLOAD_TIMEOUT_HOURS * 3600:
            return {
                "status": "expired",
                "upload_id": upload_id,
                "message": f"Upload expiré après {UPLOAD_TIMEOUT_HOURS}h d'inactivité"
            }

        # Récupérer les infos nécessaires
        job_id = upload_info.get("job_id")
        completed_files = upload_info.get("completed_files", [])
        total_files = upload_info.get("total_files", 0)
        current_file_index = len(completed_files)

        # Calculer la progression
        progress = int((current_file_index / total_files) * 100) if total_files > 0 else 0

        # Mettre à jour l'état pour indiquer que l'upload reprend
        upload_info["status"] = "resuming"
        upload_info["updated_at"] = time.time()
        upload_info["resume_count"] = upload_info.get("resume_count", 0) + 1
        _save_uploads_state(state)

        # Mettre à jour le job dans tasks.json
        if job_id:
            # v11.3: Vérifier si le job a été annulé par un admin
            # Si oui, refuser la reprise pour éviter l'incohérence RUNNING + error_message
            # v11.3.1: Vérifier aussi si le job existe encore (peut avoir été supprimé)
            job = get_job(job_id)
            if not job:
                logger.warning(f"❌ Reprise refusée: job {job_id} n'existe plus (supprimé?)")
                return {
                    "status": "not_found",
                    "upload_id": upload_id,
                    "job_id": job_id,
                    "message": "Le job associé à ce transfert n'existe plus. Veuillez relancer un nouveau transfert."
                }

            # v11.5.2: Suppression du blocage cancelled_by
            # Désormais PWA peut reprendre les jobs CANCELLED (alignement sur agent macOS)
            # La protection se fait via le blocage de device si nécessaire
            job_status = job.get("status", "")

            update_job_status(job_id, {
                "status": "RUNNING",
                "speed": "Reprise en cours...",
                "error_message": "",
                "command": None
            })
            logger.info(f"✅ Upload repris: {upload_id} (job: {job_id}) - fichier {current_file_index}/{total_files}")
        else:
            logger.warning(f"Resume sans job_id: {upload_id}")

        return {
            "status": "resumable",
            "upload_id": upload_id,
            "job_id": job_id,
            "current_file_index": current_file_index,
            "completed_files": completed_files,
            "total_files": total_files,
            "progress": progress,
            "chunk_size": CHUNK_SIZE_DEFAULT,
            "destination_base": upload_info.get("destination_base", "")
        }


def get_missing_chunks(upload_id: str, file_path: str, total_chunks: int) -> List[int]:
    """
    Retourne la liste des chunks manquants pour un fichier (pour resume).
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            return list(range(total_chunks))  # Tout manque

        safe_file_path = file_path.replace("..", "").lstrip("/")
        received = set(upload_info["received_chunks"].get(safe_file_path, []))
        all_chunks = set(range(total_chunks))

        return sorted(list(all_chunks - received))


def cleanup_old_uploads(timeout_hours: int = UPLOAD_TIMEOUT_HOURS) -> int:
    """
    Nettoie les uploads abandonnés (plus vieux que timeout_hours).
    À appeler périodiquement via un background task.

    Returns:
        Nombre d'uploads nettoyés
    """
    cleaned = 0
    now = time.time()
    timeout_seconds = timeout_hours * 3600

    with _uploads_lock:
        state = _load_uploads_state()
        uploads_to_remove = []

        for upload_id, upload_info in state["uploads"].items():
            age = now - upload_info.get("updated_at", 0)

            # Ne pas supprimer les uploads complétés récemment
            if upload_info.get("status") == "completed":
                # Garder les complétés pendant 7 jours pour référence
                if age > 7 * 24 * 3600:
                    uploads_to_remove.append(upload_id)
            elif age > timeout_seconds:
                uploads_to_remove.append(upload_id)

        for upload_id in uploads_to_remove:
            # Supprimer le dossier
            upload_dir = os.path.join(UPLOADS_DIR, upload_id)
            if os.path.exists(upload_dir):
                shutil.rmtree(upload_dir, ignore_errors=True)

            # Retirer de l'état
            del state["uploads"][upload_id]
            cleaned += 1
            logger.info(f"🧹 Upload abandonné nettoyé: {upload_id}")

        if cleaned > 0:
            _save_uploads_state(state)

    return cleaned


def mark_upload_error(
    upload_id: str,
    error_message: str,
    current_file_index: Optional[int] = None,
    uploaded_bytes: Optional[int] = None
) -> Dict[str, Any]:
    """
    Marque un upload comme en erreur et crée un job pour l'historique.

    Args:
        upload_id: ID de l'upload
        error_message: Message d'erreur
        current_file_index: Index du fichier en cours quand l'erreur s'est produite
        uploaded_bytes: Nombre de bytes uploadés avant l'erreur

    Returns:
        {"status": "recorded", "job_data": {...}} ou {"status": "not_found"}
    """
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            raise ValueError(f"Upload {upload_id} non trouvé")

        # Mettre à jour le statut
        upload_info["status"] = "error"
        upload_info["error_message"] = error_message
        upload_info["error_at"] = time.time()
        if current_file_index is not None:
            upload_info["error_file_index"] = current_file_index
        if uploaded_bytes is not None:
            upload_info["uploaded_bytes_before_error"] = uploaded_bytes

        _save_uploads_state(state)

        # =========================================================================
        # v10.10 - Mettre à jour le job existant (au lieu d'en créer un nouveau)
        # =========================================================================
        job_id = upload_info.get("job_id")

        # Calculer la progression
        total_files = upload_info.get("total_files", 0)
        completed_files = len(upload_info.get("completed_files", []))
        progress = int((completed_files / total_files) * 100) if total_files > 0 else 0

        token_name = upload_info.get("token_name", "Anonyme")

        if job_id:
            # Mettre à jour le job existant
            update_job_status(job_id, {
                "status": "TRANSFER_ERROR",
                "progress": progress,
                "speed": "Erreur",
                "error_message": error_message,
                "command": None  # Effacer toute commande en attente
            })
        else:
            # Fallback: créer un nouveau job (anciens uploads)
            job_id = f"job_{int(time.time())}_{uuid.uuid4().hex[:8]}"
            job_data = {
                "id": job_id,
                "upload_id": upload_id,
                "project_name": upload_info.get("project_name", "Inconnu"),
                "cadreur": upload_info.get("cadreur", "Inconnu"),
                "camera": upload_info.get("camera", "Inconnu"),
                "shoot_date": upload_info.get("shoot_date", ""),
                "status": "TRANSFER_ERROR",
                "progress": progress,
                "speed": "N/A",
                "source": "Agent Web",
                "agent_id": token_name,
                "drive_mountpoint": "Agent Web",
                "error_message": error_message,
                "created_at": upload_info.get("created_at", time.time()),
                "_pwa_upload": True
            }
            add_new_job(job_data)

        logger.warning(f"⚠️ Upload marqué en erreur: {upload_id} (job: {job_id}) - {error_message}")

        return {
            "status": "recorded",
            "upload_id": upload_id,
            "job_id": job_id,
            "can_resume": True,
            "completed_files": completed_files,
            "total_files": total_files
        }


def get_active_pwa_clients(timeout_seconds: int = 120) -> Dict[str, Dict[str, Any]]:
    """
    Retourne les clients PWA actifs (avec upload récent).

    v11.1: Ajout du role pour cohérence avec dashboard_sessions.
    v12.8.0: Utilise le cache d'activité pour les timestamps (plus précis).

    Args:
        timeout_seconds: Délai d'inactivité avant de considérer un client inactif

    Returns:
        Dict {client_id: {"last_seen": timestamp, "name": token_name, "role": token_role}}
    """
    now = time.time()
    active_clients = {}

    with _uploads_lock:
        state = _load_uploads_state()

        for upload_id, upload_info in state.get("uploads", {}).items():
            # Ignorer les uploads complétés ou en erreur
            status = upload_info.get("status", "")
            if status in ["completed", "error"]:
                continue

            # v12.8.0: Récupérer le timestamp depuis le cache (prioritaire) ou le JSON
            last_activity = upload_info.get("updated_at", 0)
            with _activity_cache_lock:
                if upload_id in _uploads_activity_cache:
                    cached_time = _uploads_activity_cache[upload_id].get("updated_at", 0)
                    last_activity = max(last_activity, cached_time)

            age = now - last_activity

            # Client actif si activité récente
            if age < timeout_seconds:
                client_id = upload_info.get("client_id", "unknown")
                token_name = upload_info.get("token_name", "Anonyme")
                token_role = upload_info.get("token_role", "team")
                # Garder le timestamp le plus récent par client
                if client_id not in active_clients or last_activity > active_clients[client_id]["last_seen"]:
                    active_clients[client_id] = {
                        "last_seen": last_activity,
                        "name": token_name,
                        "role": token_role
                    }

    return active_clients


def get_active_pwa_uploads(timeout_seconds: int = 120) -> List[Dict[str, Any]]:
    """
    Retourne les uploads PWA en cours avec leur progression (v10.9).
    Utilisé pour afficher les transferts PWA dans le dashboard.

    v12.8.0: Utilise le cache d'activité pour les timestamps (plus précis).

    Args:
        timeout_seconds: Délai d'inactivité avant de considérer un upload abandonné

    Returns:
        Liste de jobs "virtuels" compatibles avec l'affichage dashboard:
        [{
            "id": "upload_xxx",
            "agent_id": "Nom Utilisateur",
            "source": "Agent Web",
            "project_name": "...",
            "cadreur": "...",
            "camera": "...",
            "shoot_date": "...",
            "status": "RUNNING",
            "progress": 75,
            "speed": "...",
            "created_at": timestamp,
            "updated_at": timestamp,
            ...
        }]
    """
    now = time.time()
    active_uploads = []

    with _uploads_lock:
        state = _load_uploads_state()

        for upload_id, upload_info in state.get("uploads", {}).items():
            # Ignorer les uploads complétés ou en erreur
            status = upload_info.get("status", "")
            if status in ["completed", "error"]:
                continue

            # v12.8.0: Récupérer le timestamp depuis le cache (prioritaire) ou le JSON
            last_activity = upload_info.get("updated_at", 0)
            with _activity_cache_lock:
                if upload_id in _uploads_activity_cache:
                    cached_time = _uploads_activity_cache[upload_id].get("updated_at", 0)
                    last_activity = max(last_activity, cached_time)

            age = now - last_activity

            # Upload actif si activité récente
            if age < timeout_seconds:
                # Calculer la progression
                total_files = upload_info.get("total_files", 1)
                completed_files_set = set(upload_info.get("completed_files", []))
                total_size = upload_info.get("total_size", 1)

                # Détecter si le client PWA s'est déconnecté (pas d'activité > 30s)
                # Seuil plus court pour feedback utilisateur rapide
                is_disconnected = age > 30

                # Calculer les bytes reçus
                # v10.9.1 FIX: Ne pas double-compter les fichiers complétés
                received_bytes = 0

                # 1. Fichiers terminés: taille exacte depuis le manifest
                files_manifest = upload_info.get("files_manifest", [])
                manifest_by_path = {f.get("path"): f for f in files_manifest}

                for completed_path in completed_files_set:
                    file_info = manifest_by_path.get(completed_path, {})
                    received_bytes += file_info.get("size", 0)

                # 2. Fichiers en cours (pas encore terminés): approximation via chunks
                for file_path, chunks in upload_info.get("received_chunks", {}).items():
                    if file_path not in completed_files_set:
                        # Fichier en cours: estimer via nombre de chunks
                        received_bytes += len(chunks) * CHUNK_SIZE_DEFAULT

                # Limiter aux bytes totaux
                received_bytes = min(received_bytes, total_size)

                progress = int((received_bytes / total_size) * 100) if total_size > 0 else 0
                progress = min(progress, 99)  # Ne jamais afficher 100% tant que pas terminé

                # v10.9.1: Vitesse = juste afficher que c'est actif
                # La vraie vitesse est calculée côté client PWA
                if is_disconnected:
                    speed_str = f"⚠️ Déconnecté (il y a {int(age)}s)"
                    display_status = "PAUSED"  # Afficher comme en pause pour indiquer le problème
                elif age < 5:
                    speed_str = "Transfert..."
                    display_status = "RUNNING"
                else:
                    speed_str = f"Actif (il y a {int(age)}s)"
                    display_status = "RUNNING"

                # Construire un job "virtuel" compatible avec le dashboard
                virtual_job = {
                    "id": upload_id,
                    "agent_id": upload_info.get("token_name", "Agent Web"),
                    "source": "Agent Web",
                    "drive_mountpoint": "Agent Web",
                    "project_name": upload_info.get("project_name", "?"),
                    "cadreur": upload_info.get("cadreur", "?"),
                    "camera": upload_info.get("camera", "?"),
                    "shoot_date": upload_info.get("shoot_date", "?"),
                    "status": display_status,
                    "progress": progress,
                    "speed": speed_str,
                    "eta": "",
                    "error_message": "",
                    "verification_progress": 0,
                    "created_at": upload_info.get("created_at", now),
                    "updated_at": last_activity,
                    "final_path": upload_info.get("destination_base", ""),
                    "archived": False,
                    "visible": True,
                    "_pwa_upload": True  # Marqueur pour identifier les uploads PWA
                }

                active_uploads.append(virtual_job)

    return active_uploads
