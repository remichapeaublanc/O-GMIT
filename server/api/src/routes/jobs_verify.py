"""
Logique de vérification d'intégrité - O-GMIT API v10.18.2
Tâche de fond pour vérifier les fichiers transférés

v10.18.2: Ajout mode REVERIFY pour réparation de fichiers corrompus
v10.18.1: CORRECTION CRITIQUE - Ajout vérification xxhash64 (pas seulement taille)
v10.18: Ajout logs unifiés pour événements de vérification
v10.17.9: Fix encodage Unicode NFC/NFD pour noms de fichiers avec accents
"""
import os
import logging
import unicodedata
import xxhash

from state import get_job, update_job_status, add_history_entry
from unified_logs import log_job

logger = logging.getLogger(__name__)

# Constantes pour le calcul de hash (DOIT être identique à agent macOS!)
HASH_THRESHOLD_SIZE = 50 * 1024 * 1024  # 50 Mo - au-delà, hash partiel
SAMPLE_SIZE = 1024 * 1024  # 1 Mo - taille échantillon début/fin (identique à agent)

# Chemin de montage NAS
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_MOUNT", "/app/mnt_data")


def _compute_file_hash(file_path: str, file_size: int, relative_path: str) -> str:
    """
    Calcule le hash d'un fichier selon la même logique que l'agent macOS.

    - Gros fichiers (>50Mo): hash du début (4Mo) + fin (4Mo) = "quick_v1"
    - Petits fichiers: signature virtuelle basée sur taille + chemin = "small_xxxx"

    Returns:
        Le hash xxhash64 au même format que l'agent
    """
    try:
        if file_size > HASH_THRESHOLD_SIZE:
            # Gros fichiers: hash du début + fin (identique à agent)
            hasher = xxhash.xxh64()
            with open(file_path, 'rb') as f:
                hasher.update(f.read(SAMPLE_SIZE))
                if file_size > SAMPLE_SIZE:
                    f.seek(max(0, file_size - SAMPLE_SIZE))
                    hasher.update(f.read(SAMPLE_SIZE))
            return hasher.hexdigest()
        else:
            # Petits fichiers: signature virtuelle (taille + chemin)
            hasher = xxhash.xxh64()
            sig_data = f"{file_size}_{relative_path}"
            hasher.update(sig_data.encode('utf-8'))
            return f"small_{hasher.hexdigest()}"
    except Exception as e:
        logger.error(f"Erreur calcul hash {file_path}: {e}")
        return "ERROR"


def verify_integrity_task(job_id: str, manifest: dict):
    """
    Exécute la vérification xxHash côté serveur (NAS).
    Cette fonction tourne en arrière-plan pour ne pas bloquer l'API.
    """
    try:
        _verify_integrity_task_impl(job_id, manifest)
    except Exception as e:
        logger.error(f"❌ [Job {job_id}] Erreur critique dans verify_integrity_task: {e}", exc_info=True)
        try:
            update_job_status(job_id, {
                "status": "FAILED",
                "error_message": f"Erreur vérification: {str(e)[:100]}"
            })
        except Exception:
            pass


def _verify_integrity_task_impl(job_id: str, manifest: dict):
    """Implémentation de la vérification."""
    logger.info(f"🔍 [Job {job_id}] Démarrage vérification serveur...")

    job = get_job(job_id)
    if not job:
        logger.error(f"[Job {job_id}] Job introuvable pour vérification.")
        return

    # Priorité au chemin final
    ui_path = job.get("final_path") or job.get("destination_path", "")

    if not ui_path.startswith("/nas"):
        logger.error(f"[Job {job_id}] Chemin invalide pour vérification: {ui_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Chemin serveur invalide"})
        return

    # Mapping /nas -> NAS_ROOT_MOUNT_POINT
    rel_path = ui_path.replace("/nas", "", 1).lstrip("/")
    real_path = os.path.join(NAS_ROOT_MOUNT_POINT, rel_path)

    logger.info(f"[Job {job_id}] Chemin physique vérifié : {real_path}")

    if not os.path.exists(real_path):
        logger.error(f"[Job {job_id}] Dossier introuvable sur le NAS : {real_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Dossier introuvable sur le NAS"})
        return

    update_job_status(job_id, {"status": "VERIFYING_SERVER", "verification_progress": 0})

    # v11.2: Traçabilité - Démarrage vérification
    add_history_entry(
        job_id=job_id,
        action="VERIFICATION_STARTED",
        actor_type="system",
        details={"total_files": len(manifest.get("files", []))}
    )

    files_list = manifest.get("files", [])
    total_files = len(files_list)
    errors = []
    verified_count = 0
    valid_files_count = 0  # v10.19: Compter les fichiers réellement valides
    valid_files_size = 0   # v10.19.3: Taille totale des fichiers validés

    for f in files_list:
        f_rel = f.get("path")
        expected_hash = f.get("xxhash64")
        expected_size = f.get("size", 0)

        # v10.17.9: Normaliser en NFC pour compatibilité macOS (NFD) -> Linux (NFC)
        # macOS utilise NFD (décomposé): é = e + accent combinant
        # Linux utilise NFC (composé): é = caractère unique
        f_rel_normalized = unicodedata.normalize("NFC", f_rel)
        f_full = os.path.join(real_path, f_rel_normalized)

        file_valid = False
        if not os.path.exists(f_full):
            errors.append(f"Manquant: {f_rel}")
        else:
            actual_size = os.path.getsize(f_full)
            if actual_size != expected_size:
                errors.append(f"Taille incorrecte: {f_rel} (attendu {expected_size}, reçu {actual_size})")
            elif expected_hash:
                # v10.18.1: CORRECTION CRITIQUE - Vérifier le hash xxhash64
                # IMPORTANT: Utiliser f_rel (chemin original du manifeste, en NFD macOS)
                # et non f_rel_normalized (NFC), car l'agent calcule le hash avec NFD
                actual_hash = _compute_file_hash(f_full, actual_size, f_rel)
                if actual_hash != expected_hash:
                    errors.append(f"Hash incorrect: {f_rel} (attendu {expected_hash[:16]}..., reçu {actual_hash[:16]}...)")
                    logger.warning(f"[Job {job_id}] Hash mismatch: {f_rel} (expected={expected_hash}, actual={actual_hash})")
                else:
                    file_valid = True
            else:
                # Pas de hash attendu mais taille OK = fichier valide
                file_valid = True

        if file_valid:
            valid_files_count += 1
            valid_files_size += expected_size  # v10.19.3: Accumuler la taille des fichiers validés

        verified_count += 1
        if verified_count % 10 == 0:
            prog = int((verified_count / total_files) * 100)
            update_job_status(job_id, {"verification_progress": prog})

    if errors:
        logger.error(f"[Job {job_id}] Echec vérification : {errors}")
        # v10.19.3: Stocker les infos de transfert réel même en cas d'erreur
        update_job_status(job_id, {
            "status": "CORRUPTED",
            "error_message": f"{len(errors)} erreurs intégrité",
            "completed_files": valid_files_count,  # Fichiers réellement valides
            "transferred_files": valid_files_count,  # v10.19.3: Pour affichage cohérent
            "transferred_size": valid_files_size     # v10.19.3: Taille réellement transférée
        })
        # Log unifié - échec vérification (PAS de category= car log_job l'ajoute déjà)
        log_job("ERROR", "api", f"Vérification échouée: {len(errors)} erreurs d'intégrité",
                job_id=job_id, details={"errors": errors[:5]})
    else:
        logger.info(f"✅ [Job {job_id}] Vérification Succès !")

        # Fusion historique doublon
        old_job = get_job(job_id)
        final_msg = ""
        if old_job and "Doublon" in old_job.get("error_message", ""):
            final_msg = f"{old_job.get('error_message').split('(')[0].strip()} (VERIFIED_OK)"

        # v10.19.3: Mettre à jour les infos de transfert réel pour affichage cohérent
        update_job_status(job_id, {
            "status": "VERIFIED_OK",
            "verification_progress": 100,
            "error_message": final_msg,
            "completed_files": valid_files_count,    # v10.19: Nombre réel de fichiers valides
            "transferred_files": valid_files_count,  # v10.19.3: Pour affichage cohérent
            "transferred_size": valid_files_size     # v10.19.3: Taille réellement transférée
        })

        # Log unifié - vérification réussie (PAS de category= car log_job l'ajoute déjà)
        project = old_job.get("project_name", "?") if old_job else "?"
        cadreur = old_job.get("cadreur", "?") if old_job else "?"
        camera = old_job.get("camera", "?") if old_job else "?"
        log_job("INFO", "api", f"Vérification OK: {project}/{cadreur}/{camera} ({total_files} fichiers)",
                job_id=job_id, details={"total_files": total_files, "path": ui_path})


def reverify_from_nas(job_id: str):
    """
    v10.18.2: Re-vérifie un job en scannant directement les fichiers sur le NAS.

    Utile pour:
    - Jobs marqués CORRUPTED à tort (bug corrigé)
    - Vérification après réparation manuelle de fichiers
    - Validation sans avoir le manifeste original

    Cette fonction scanne le dossier sur le NAS et vérifie que chaque fichier:
    - Existe et est lisible
    - A un hash cohérent (peut être calculé sans erreur)

    Comme on n'a pas le manifeste source (carte), on ne peut pas comparer
    les hashes avec la source. On vérifie juste l'intégrité du stockage NAS.
    """
    try:
        _reverify_from_nas_impl(job_id)
    except Exception as e:
        logger.error(f"❌ [Job {job_id}] Erreur critique dans reverify_from_nas: {e}", exc_info=True)
        try:
            update_job_status(job_id, {
                "status": "FAILED",
                "error_message": f"Erreur re-vérification: {str(e)[:100]}"
            })
        except Exception:
            pass


def _reverify_from_nas_impl(job_id: str):
    """Implémentation de la re-vérification depuis le NAS."""
    logger.info(f"🔄 [Job {job_id}] Démarrage re-vérification depuis NAS...")

    job = get_job(job_id)
    if not job:
        logger.error(f"[Job {job_id}] Job introuvable pour re-vérification.")
        return

    ui_path = job.get("final_path") or job.get("destination_path", "")

    if not ui_path.startswith("/nas"):
        logger.error(f"[Job {job_id}] Chemin invalide pour re-vérification: {ui_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Chemin serveur invalide"})
        return

    rel_path = ui_path.replace("/nas", "", 1).lstrip("/")
    real_path = os.path.join(NAS_ROOT_MOUNT_POINT, rel_path)

    if not os.path.exists(real_path):
        logger.error(f"[Job {job_id}] Dossier introuvable sur le NAS: {real_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Dossier introuvable sur le NAS"})
        return

    update_job_status(job_id, {"status": "VERIFYING_SERVER", "verification_progress": 0, "error_message": ""})

    # Scanner tous les fichiers dans le dossier
    all_files = []
    for root, dirs, files in os.walk(real_path):
        # Exclure les dossiers système
        dirs[:] = [d for d in dirs if d not in {".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information"}]
        for fname in files:
            # Exclure les fichiers système
            if fname in {".DS_Store", ".localized", "Thumbs.db", "desktop.ini"}:
                continue
            if fname.startswith(".") or fname.startswith("._"):
                continue
            full_path = os.path.join(root, fname)
            rel = os.path.relpath(full_path, real_path)
            all_files.append((full_path, rel))

    total_files = len(all_files)
    if total_files == 0:
        logger.error(f"[Job {job_id}] Aucun fichier trouvé dans {real_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Dossier vide sur le NAS"})
        return

    logger.info(f"[Job {job_id}] Re-vérification de {total_files} fichiers...")

    errors = []
    verified_count = 0
    valid_files_count = 0  # v10.19: Compter les fichiers réellement valides

    for full_path, rel_path in all_files:
        file_valid = False
        try:
            file_size = os.path.getsize(full_path)
            # Calculer le hash pour vérifier que le fichier est lisible
            computed_hash = _compute_file_hash(full_path, file_size, rel_path)
            if computed_hash == "ERROR":
                errors.append(f"Illisible: {rel_path}")
            else:
                file_valid = True
        except Exception as e:
            errors.append(f"Erreur: {rel_path} ({str(e)[:50]})")

        if file_valid:
            valid_files_count += 1

        verified_count += 1
        if verified_count % 10 == 0:
            prog = int((verified_count / total_files) * 100)
            update_job_status(job_id, {"verification_progress": prog})

    if errors:
        logger.error(f"[Job {job_id}] Re-vérification échouée: {errors}")
        # v10.19: Stocker aussi total_files pour référence et valid_files_count
        update_job_status(job_id, {
            "status": "CORRUPTED",
            "error_message": f"{len(errors)} fichiers illisibles",
            "total_files": total_files,
            "completed_files": valid_files_count
        })
        log_job("ERROR", "api", f"Re-vérification échouée: {len(errors)} erreurs",
                job_id=job_id, details={"errors": errors[:5]})
    else:
        logger.info(f"✅ [Job {job_id}] Re-vérification réussie! {total_files} fichiers valides.")
        update_job_status(job_id, {
            "status": "VERIFIED_OK",
            "verification_progress": 100,
            "error_message": "",
            "total_files": total_files,  # v10.19: Mettre à jour total_files depuis scan NAS
            "completed_files": valid_files_count  # v10.19: Nombre réel de fichiers valides
        })
        log_job("INFO", "api", f"Re-vérification OK: {total_files} fichiers valides",
                job_id=job_id, details={"total_files": total_files, "path": ui_path})


def reverify_with_manifest_task(job_id: str, manifest: dict):
    """
    v10.18.2: Re-vérifie un job CORRUPTED avec un nouveau manifest de la carte.

    Workflow REVERIFY:
    1. L'agent recalcule le manifest de la carte
    2. L'agent envoie ce manifest au serveur via cet endpoint
    3. Le serveur compare avec les fichiers sur le NAS
    4. Si tout OK → VERIFIED_OK (c'était un faux négatif)
    5. Si erreurs → retourne la liste des fichiers à recopier → REPAIR_NEEDED

    Args:
        job_id: ID du job à re-vérifier
        manifest: Nouveau manifest calculé depuis la carte source
    """
    try:
        _reverify_with_manifest_impl(job_id, manifest)
    except Exception as e:
        logger.error(f"❌ [Job {job_id}] Erreur critique dans reverify_with_manifest: {e}", exc_info=True)
        try:
            update_job_status(job_id, {
                "status": "FAILED",
                "error_message": f"Erreur re-vérification: {str(e)[:100]}"
            })
        except Exception:
            pass


def _reverify_with_manifest_impl(job_id: str, manifest: dict):
    """Implémentation de la re-vérification avec manifest source."""
    logger.info(f"🔄 [Job {job_id}] Démarrage REVERIFY avec manifest source...")

    job = get_job(job_id)
    if not job:
        logger.error(f"[Job {job_id}] Job introuvable pour REVERIFY.")
        return

    ui_path = job.get("final_path") or job.get("destination_path", "")

    if not ui_path.startswith("/nas"):
        logger.error(f"[Job {job_id}] Chemin invalide pour REVERIFY: {ui_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Chemin serveur invalide"})
        return

    rel_path = ui_path.replace("/nas", "", 1).lstrip("/")
    real_path = os.path.join(NAS_ROOT_MOUNT_POINT, rel_path)

    if not os.path.exists(real_path):
        logger.error(f"[Job {job_id}] Dossier introuvable sur le NAS: {real_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Dossier introuvable sur le NAS"})
        return

    update_job_status(job_id, {"status": "VERIFYING_SERVER", "verification_progress": 0, "error_message": ""})

    files_list = manifest.get("files", [])
    total_files = len(files_list)

    if total_files == 0:
        logger.error(f"[Job {job_id}] Manifest vide reçu pour REVERIFY")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Manifest source vide"})
        return

    logger.info(f"[Job {job_id}] REVERIFY: comparaison de {total_files} fichiers...")

    corrupted_files = []  # Liste des fichiers à recopier
    verified_count = 0
    valid_files_count = 0  # v10.19: Compter les fichiers réellement valides

    for f in files_list:
        f_rel = f.get("path")
        expected_hash = f.get("xxhash64")
        expected_size = f.get("size", 0)

        # Normaliser en NFC pour Linux
        f_rel_normalized = unicodedata.normalize("NFC", f_rel)
        f_full = os.path.join(real_path, f_rel_normalized)

        error_type = None

        if not os.path.exists(f_full):
            error_type = "missing"
        else:
            actual_size = os.path.getsize(f_full)
            if actual_size != expected_size:
                error_type = "size_mismatch"
            elif expected_hash:
                # Utiliser f_rel original (NFD) pour le calcul du hash
                actual_hash = _compute_file_hash(f_full, actual_size, f_rel)
                if actual_hash != expected_hash:
                    error_type = "hash_mismatch"
                    logger.warning(f"[Job {job_id}] REVERIFY hash mismatch: {f_rel}")

        if error_type:
            corrupted_files.append({
                "path": f_rel,
                "size": expected_size,
                "xxhash64": expected_hash,
                "error": error_type
            })
        else:
            valid_files_count += 1  # v10.19: Fichier valide

        verified_count += 1
        if verified_count % 10 == 0:
            prog = int((verified_count / total_files) * 100)
            update_job_status(job_id, {"verification_progress": prog})

    if corrupted_files:
        # Stocker la liste des fichiers à réparer dans le job
        logger.warning(f"[Job {job_id}] REVERIFY: {len(corrupted_files)} fichiers à réparer")
        update_job_status(job_id, {
            "status": "REPAIR_NEEDED",
            "verification_progress": 100,
            "error_message": f"{len(corrupted_files)} fichiers à réparer",
            "corrupted_files": corrupted_files,  # Liste pour l'agent
            "completed_files": valid_files_count  # v10.19: Fichiers valides
        })
        log_job("WARNING", "api", f"REVERIFY: {len(corrupted_files)} fichiers corrompus détectés",
                job_id=job_id, details={"count": len(corrupted_files), "files": [f["path"] for f in corrupted_files[:5]]})
    else:
        # Tout est OK, c'était un faux négatif
        logger.info(f"✅ [Job {job_id}] REVERIFY réussi! Tous les {total_files} fichiers sont valides.")
        update_job_status(job_id, {
            "status": "VERIFIED_OK",
            "verification_progress": 100,
            "error_message": "",
            "completed_files": valid_files_count  # v10.19: Nombre réel de fichiers valides
        })
        log_job("INFO", "api", f"REVERIFY OK: {total_files} fichiers valides (faux négatif corrigé)",
                job_id=job_id, details={"total_files": total_files})
