"""
O-GMIT Brique 2 - Pipeline de Traitement
==========================================
Orchestration du flux complet de préparation des rushes.

Étapes du pipeline:
1. SCAN      - Lister tous les fichiers du dossier source
2. CLASSIFY  - Classifier les fichiers (MASTER, SYMBIOTE, PARASITE)
3. HASH      - Calculer les deep_hash pour déduplication
4. INDEX     - Insérer dans la BDD avec détection doublons
5. EXTRACT   - Extraire les métadonnées (FFprobe + sidecars)
6. QUEUE     - Ajouter les rushes à la file d'attente proxy
7. VERIFY    - Vérification finale miroir RUSHES ↔ PROXIES

v1.0 - 2025-12-08
"""

import os
import logging
import subprocess
import json
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import database as db
import paths  # v12.1: Module de conversion des chemins
from deep_hash import compute_deep_hash_with_meta
from filter_rules import identify_source, classify_file, FileCategory

logger = logging.getLogger(__name__)

# Configuration
MAX_HASH_WORKERS = 4  # Threads parallèles pour calcul hash
MAX_FFPROBE_WORKERS = 2  # Threads parallèles pour FFprobe


# =============================================================================
# ÉTAPE 1: SCAN DU DOSSIER
# =============================================================================

def scan_folder(source_path: str) -> Dict[str, List[Dict]]:
    """
    Scanne un dossier et liste tous les fichiers.

    Args:
        source_path: Chemin du dossier à scanner (peut être /nas/, /app/mnt_data/, ou relatif)

    Returns:
        {
            "masters": [fichiers vidéo/audio],
            "symbiotes": [fichiers métadonnées],
            "parasites": [fichiers à ignorer],
            "source_type": "SONY", "RED", etc.,
            "stats": {total, masters_count, symbiotes_count, parasites_count}
        }
    """
    # v12.1: Convertir le chemin vers le format local Docker
    local_path = paths.to_local_path(source_path)
    if local_path != source_path:
        logger.info(f"Chemin converti: {source_path} -> {local_path}")

    root = Path(local_path)

    if not root.exists():
        raise FileNotFoundError(f"Dossier non trouvé: {source_path} (converti: {local_path})")

    # Identifier le type de source (fabricant) - utiliser le chemin local converti
    source_type = identify_source(local_path)
    logger.info(f"Source identifiée: {source_type}")

    result = {
        "source_type": source_type,
        "masters": [],
        "symbiotes": [],
        "parasites": [],
        "stats": {
            "total_scanned": 0,
            "masters_count": 0,
            "symbiotes_count": 0,
            "parasites_count": 0,
        }
    }

    for file_path in root.rglob("*"):
        if file_path.is_file():
            result["stats"]["total_scanned"] += 1

            rel_path = str(file_path.relative_to(root))
            category = classify_file(str(file_path), source_type)

            file_info = {
                "source_path": str(file_path),
                "relative_path": rel_path,
                "filename": file_path.name,
                "extension": file_path.suffix.lower(),
                "file_size": file_path.stat().st_size,
            }

            if category == FileCategory.MASTER:
                # Déterminer si c'est vidéo ou audio
                video_ext = [".mp4", ".mov", ".mxf", ".avi", ".mkv", ".r3d", ".braw", ".ari", ".arx", ".crm", ".nev", ".insv"]
                audio_ext = [".wav", ".mp3", ".aac", ".aiff"]

                if file_info["extension"] in video_ext:
                    file_info["category"] = "video"
                elif file_info["extension"] in audio_ext:
                    file_info["category"] = "audio"
                else:
                    file_info["category"] = "video"  # Défaut

                result["masters"].append(file_info)
                result["stats"]["masters_count"] += 1

            elif category == FileCategory.SYMBIOTE:
                file_info["symbiote_type"] = file_info["extension"].replace(".", "")
                result["symbiotes"].append(file_info)
                result["stats"]["symbiotes_count"] += 1

            else:
                result["parasites"].append(file_info)
                result["stats"]["parasites_count"] += 1

    logger.info(
        f"Scan terminé: {result['stats']['masters_count']} masters, "
        f"{result['stats']['symbiotes_count']} symbiotes, "
        f"{result['stats']['parasites_count']} parasites"
    )

    return result


# =============================================================================
# ÉTAPE 2: CALCUL DES HASHES
# =============================================================================

def compute_hashes(files: List[Dict], progress_callback=None) -> List[Dict]:
    """
    Calcule les deep_hash de tous les fichiers en parallèle.

    Args:
        files: Liste de fichiers avec source_path
        progress_callback: Fonction(current, total) appelée après chaque fichier

    Returns:
        Liste des fichiers avec deep_hash ajouté
    """
    total = len(files)
    completed = 0

    def process_file(file_info):
        nonlocal completed
        result = compute_deep_hash_with_meta(file_info["source_path"])
        if result:
            file_info["deep_hash"], _ = result
        else:
            file_info["deep_hash"] = None
            logger.warning(f"Hash échoué pour: {file_info['filename']}")

        completed += 1
        if progress_callback:
            progress_callback(completed, total)

        return file_info

    # Utiliser ThreadPoolExecutor pour paralléliser
    with ThreadPoolExecutor(max_workers=MAX_HASH_WORKERS) as executor:
        futures = {executor.submit(process_file, f): f for f in files}
        results = []
        for future in as_completed(futures):
            results.append(future.result())

    # Filtrer les fichiers sans hash valide
    valid_files = [f for f in results if f.get("deep_hash")]
    invalid_count = len(results) - len(valid_files)

    if invalid_count > 0:
        logger.warning(f"{invalid_count} fichiers sans hash valide")

    return valid_files


# =============================================================================
# ÉTAPE 3: INDEXATION DANS LA BDD
# =============================================================================

def index_files(
    task_id: str,
    masters: List[Dict],
    symbiotes: List[Dict]
) -> Dict[str, int]:
    """
    Indexe les fichiers dans la base de données.

    Args:
        task_id: ID de la tâche
        masters: Liste des fichiers vidéo/audio avec deep_hash
        symbiotes: Liste des fichiers métadonnées

    Returns:
        {"rushes_created": n, "symbiotes_created": n, "duplicates_found": n}
    """
    stats = {
        "rushes_created": 0,
        "symbiotes_created": 0,
        "duplicates_found": 0,
    }

    # Indexer les rushes (masters)
    for master in masters:
        rush_id = db.create_rush(
            task_id=task_id,
            deep_hash=master["deep_hash"],
            file_size=master["file_size"],
            source_path=master["source_path"],
            relative_path=master["relative_path"],
            filename=master["filename"],
            extension=master["extension"],
            category=master.get("category", "video"),
        )
        stats["rushes_created"] += 1

        # Vérifier si c'était un doublon
        rush = db.get_rush(rush_id)
        if rush and rush.get("is_duplicate"):
            stats["duplicates_found"] += 1

    # Indexer les symbiotes
    stats["symbiotes_created"] = db.create_symbiotes_batch(task_id, symbiotes)

    logger.info(
        f"Indexation: {stats['rushes_created']} rushes, "
        f"{stats['symbiotes_created']} symbiotes, "
        f"{stats['duplicates_found']} doublons"
    )

    return stats


# =============================================================================
# ÉTAPE 4: EXTRACTION DES MÉTADONNÉES
# =============================================================================

def extract_metadata(task_id: str, progress_callback=None) -> Dict[str, int]:
    """
    Extrait les métadonnées de tous les rushes d'une tâche.

    Pour les doublons, copie les métadonnées de l'original.

    Args:
        task_id: ID de la tâche
        progress_callback: Fonction(current, total)

    Returns:
        {"extracted": n, "copied": n, "failed": n}
    """
    rushes = db.get_rushes_by_task(task_id)
    total = len(rushes)
    stats = {"extracted": 0, "copied": 0, "failed": 0}

    def process_rush(rush, index):
        # Si c'est un doublon avec original ayant déjà des métadonnées
        if rush.get("is_duplicate") and rush.get("duplicate_of_id"):
            original = db.get_rush(rush["duplicate_of_id"])
            if original and original.get("duration_ms"):
                db.copy_metadata_from_duplicate(rush["id"], original["id"])
                return "copied"

        # Sinon, extraire avec FFprobe
        metadata = extract_ffprobe_metadata(rush["source_path"])
        if metadata:
            db.update_rush_metadata(
                rush_id=rush["id"],
                duration_ms=metadata.get("duration_ms"),
                framerate=metadata.get("framerate"),
                resolution=metadata.get("resolution"),
                codec_video=metadata.get("codec_video"),
                codec_audio=metadata.get("codec_audio"),
                color_profile=metadata.get("color_profile"),
                timecode_start=metadata.get("timecode_start"),
                audio_channels=metadata.get("audio_channels"),
                audio_sample_rate=metadata.get("audio_sample_rate"),
                bit_depth=metadata.get("bit_depth"),
                metadata_source="ffprobe",
                metadata_confidence="RELIABLE",
            )
            return "extracted"
        else:
            return "failed"

    # Traitement parallèle
    with ThreadPoolExecutor(max_workers=MAX_FFPROBE_WORKERS) as executor:
        futures = {executor.submit(process_rush, r, i): r for i, r in enumerate(rushes)}

        completed = 0
        for future in as_completed(futures):
            result = future.result()
            stats[result] += 1
            completed += 1

            if progress_callback:
                progress_callback(completed, total)

    logger.info(
        f"Métadonnées: {stats['extracted']} extraites, "
        f"{stats['copied']} copiées, "
        f"{stats['failed']} échecs"
    )

    return stats


def extract_ffprobe_metadata(file_path: str) -> Optional[Dict[str, Any]]:
    """
    Extrait les métadonnées d'un fichier avec FFprobe.

    Returns:
        Dict avec les métadonnées ou None si erreur
    """
    if not os.path.exists(file_path):
        return None

    try:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            file_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode != 0:
            logger.warning(f"FFprobe échec pour: {file_path}")
            return None

        data = json.loads(result.stdout)

        metadata = {}

        # Format général
        fmt = data.get("format", {})
        duration_sec = float(fmt.get("duration", 0))
        metadata["duration_ms"] = int(duration_sec * 1000) if duration_sec else None

        # Streams
        for stream in data.get("streams", []):
            codec_type = stream.get("codec_type")

            if codec_type == "video":
                metadata["codec_video"] = stream.get("codec_name")
                metadata["resolution"] = f"{stream.get('width')}x{stream.get('height')}"

                # Framerate
                r_frame_rate = stream.get("r_frame_rate", "0/1")
                if "/" in r_frame_rate:
                    num, den = r_frame_rate.split("/")
                    if int(den) > 0:
                        fps = round(int(num) / int(den), 3)
                        metadata["framerate"] = str(fps)

                # Profil couleur
                color_space = stream.get("color_space", "")
                color_transfer = stream.get("color_transfer", "")
                if "bt2020" in color_space.lower() or "slog" in color_transfer.lower():
                    metadata["color_profile"] = "S-Log3"
                elif "bt709" in color_space.lower():
                    metadata["color_profile"] = "Rec709"
                elif "hlg" in color_transfer.lower():
                    metadata["color_profile"] = "HLG"

                # Timecode
                tags = stream.get("tags", {})
                metadata["timecode_start"] = tags.get("timecode")

                # Bit depth
                metadata["bit_depth"] = stream.get("bits_per_raw_sample")

            elif codec_type == "audio":
                if "codec_audio" not in metadata:  # Premier flux audio
                    metadata["codec_audio"] = stream.get("codec_name")
                    metadata["audio_channels"] = stream.get("channels")
                    metadata["audio_sample_rate"] = int(stream.get("sample_rate", 0)) or None

        return metadata

    except subprocess.TimeoutExpired:
        logger.warning(f"FFprobe timeout: {file_path}")
        return None
    except json.JSONDecodeError:
        logger.warning(f"FFprobe JSON invalide: {file_path}")
        return None
    except Exception as e:
        logger.error(f"FFprobe erreur: {file_path}: {e}")
        return None


# =============================================================================
# ÉTAPE 5: MISE EN FILE D'ATTENTE PROXY
# =============================================================================

def queue_for_proxy(task_id: str) -> int:
    """
    Ajoute tous les rushes d'une tâche à la file d'attente proxy.

    Returns:
        Nombre de rushes mis en queue
    """
    rushes = db.get_rushes_by_task(task_id, proxy_status="PENDING")
    count = 0

    for rush in rushes:
        # Ignorer si action manuelle SKIP
        if rush.get("manual_action") == "SKIP":
            continue

        db.update_rush_proxy_status(rush["id"], "QUEUED")
        count += 1

    logger.info(f"Tâche {task_id}: {count} rushes en queue proxy")
    return count


# =============================================================================
# PIPELINE PRINCIPAL
# =============================================================================

async def run_pipeline(
    task_id: str,
    source_path: str,
    status_callback=None
) -> Dict[str, Any]:
    """
    Exécute le pipeline complet pour une tâche.

    Args:
        task_id: ID de la tâche
        source_path: Chemin du dossier source
        status_callback: Fonction async (stage, progress, message)

    Returns:
        Rapport complet du pipeline
    """
    report = {
        "task_id": task_id,
        "started_at": datetime.now().isoformat(),
        "stages": {},
        "success": False,
        "error": None,
    }

    async def update_status(stage: str, progress: int = 0, message: str = ""):
        if status_callback:
            await status_callback(stage, progress, message)
        logger.info(f"[{stage}] {progress}% - {message}")

    try:
        # --- STAGE 1: SCAN ---
        await update_status("SCANNING", 0, "Scan du dossier...")
        db.update_task_status(task_id, "SCANNING")

        scan_result = scan_folder(source_path)
        report["stages"]["scan"] = scan_result["stats"]

        # Mettre à jour le fabricant dans la tâche
        with db.get_connection() as conn:
            conn.execute(
                "UPDATE tasks SET manufacturer = ? WHERE id = ?",
                (scan_result["source_type"], task_id)
            )
            conn.commit()

        await update_status("SCANNING", 100, f"{scan_result['stats']['masters_count']} masters trouvés")

        # --- STAGE 2: HASHING ---
        await update_status("HASHING", 0, "Calcul des signatures...")
        db.update_task_status(task_id, "HASHING")

        def hash_progress(current, total):
            pct = int(current / total * 100) if total > 0 else 0
            # Note: On ne peut pas await ici car c'est un callback sync

        masters_with_hash = compute_hashes(
            scan_result["masters"],
            progress_callback=hash_progress
        )

        report["stages"]["hash"] = {
            "total": len(scan_result["masters"]),
            "hashed": len(masters_with_hash),
        }

        await update_status("HASHING", 100, f"{len(masters_with_hash)} fichiers hashés")

        # --- STAGE 3: INDEXATION ---
        await update_status("INDEXING", 0, "Indexation des fichiers...")

        index_stats = index_files(
            task_id,
            masters_with_hash,
            scan_result["symbiotes"]
        )
        report["stages"]["index"] = index_stats

        await update_status("INDEXING", 100, f"{index_stats['duplicates_found']} doublons détectés")

        # --- STAGE 4: EXTRACTION MÉTADONNÉES ---
        await update_status("EXTRACTING", 0, "Extraction des métadonnées...")
        db.update_task_status(task_id, "EXTRACTING")

        def extract_progress(current, total):
            pass  # Callback sync

        extract_stats = extract_metadata(task_id, progress_callback=extract_progress)
        report["stages"]["extract"] = extract_stats

        await update_status("EXTRACTING", 100, f"{extract_stats['extracted']} métadonnées extraites")

        # --- STAGE 5: MISE EN QUEUE PROXY ---
        await update_status("PROXYING", 0, "Préparation de la file proxy...")
        db.update_task_status(task_id, "PROXYING")

        queued_count = queue_for_proxy(task_id)
        report["stages"]["queue"] = {"queued": queued_count}

        await update_status("PROXYING", 10, f"{queued_count} rushes en attente de proxy")

        # Mettre à jour les stats de la tâche
        db.update_task_stats(task_id)

        # Le status reste PROXYING jusqu'à ce que tous les proxies soient générés
        # Le worker appellera check_task_completion() après chaque proxy

        report["success"] = True
        report["completed_at"] = datetime.now().isoformat()

        return report

    except Exception as e:
        logger.error(f"Pipeline erreur: {e}")
        report["error"] = str(e)
        db.update_task_status(task_id, "ERROR", error_message=str(e))
        return report


def check_task_completion(task_id: str) -> bool:
    """
    Vérifie si une tâche est complète (tous les proxies générés).
    Appelé par le worker après chaque proxy.

    Returns:
        True si la tâche est maintenant complète
    """
    rushes = db.get_rushes_by_task(task_id)

    pending = sum(1 for r in rushes if r["proxy_status"] in ("PENDING", "QUEUED", "PROCESSING"))
    errors = sum(1 for r in rushes if r["proxy_status"] == "ERROR")

    if pending == 0:
        # Tous les proxies sont traités
        db.update_task_stats(task_id)

        if errors > 0:
            db.update_task_status(task_id, "WARNING", f"{errors} erreurs de proxy")
        else:
            db.update_task_status(task_id, "SUCCESS")

        logger.info(f"Tâche {task_id} terminée: {len(rushes)} rushes, {errors} erreurs")
        return True

    return False


# =============================================================================
# CRÉATION DE TÂCHE (point d'entrée)
# =============================================================================

def create_task_from_webhook(
    job_id: str,
    final_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
) -> Optional[str]:
    """
    Crée une tâche depuis un webhook Brique 1.
    Vérifie d'abord si une tâche existe déjà pour ce job_id.

    Returns:
        task_id si créé, None si déjà existant
    """
    # Vérifier si déjà traité
    existing = db.get_task_by_job_id(job_id)
    if existing:
        logger.debug(f"Tâche déjà existante pour job {job_id}")
        return None

    task_id = db.create_task(
        source_path=final_path,
        source_type="webhook",
        job_id=job_id,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        priority=db.Priority.FIFO.value,
    )

    logger.info(f"Tâche créée depuis webhook: {task_id} (job: {job_id})")
    return task_id


def create_manual_task(
    source_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    priority: int = 1,
) -> str:
    """
    Crée une tâche manuelle (sans Brique 1).

    Returns:
        task_id
    """
    task_id = db.create_task(
        source_path=source_path,
        source_type="manual",
        job_id=None,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        priority=priority,
    )

    logger.info(f"Tâche manuelle créée: {task_id} ({source_path})")
    return task_id
