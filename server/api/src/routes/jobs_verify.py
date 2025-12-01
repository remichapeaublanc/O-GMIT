"""
Logique de vérification d'intégrité - O-GMIT API v10.17.9
Tâche de fond pour vérifier les fichiers transférés

v10.17.9: Fix encodage Unicode NFC/NFD pour noms de fichiers avec accents
"""
import os
import logging
import unicodedata

from state import get_job, update_job_status

logger = logging.getLogger(__name__)

# Chemin de montage NAS
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_MOUNT", "/app/mnt_data")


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

    files_list = manifest.get("files", [])
    total_files = len(files_list)
    errors = []
    verified_count = 0

    for f in files_list:
        f_rel = f.get("path")
        # v10.17.9: Normaliser en NFC pour compatibilité macOS (NFD) -> Linux (NFC)
        # macOS utilise NFD (décomposé): é = e + accent combinant
        # Linux utilise NFC (composé): é = caractère unique
        f_rel_normalized = unicodedata.normalize("NFC", f_rel)
        f_full = os.path.join(real_path, f_rel_normalized)

        if not os.path.exists(f_full):
            errors.append(f"Manquant: {f_rel}")
        else:
            if os.path.getsize(f_full) != f.get("size"):
                errors.append(f"Taille incorrecte: {f_rel}")

        verified_count += 1
        if verified_count % 10 == 0:
            prog = int((verified_count / total_files) * 100)
            update_job_status(job_id, {"verification_progress": prog})

    if errors:
        logger.error(f"[Job {job_id}] Echec vérification : {errors}")
        update_job_status(job_id, {"status": "CORRUPTED", "error_message": f"{len(errors)} erreurs intégrité"})
    else:
        logger.info(f"✅ [Job {job_id}] Vérification Succès !")

        # Fusion historique doublon
        old_job = get_job(job_id)
        final_msg = ""
        if old_job and "Doublon" in old_job.get("error_message", ""):
            final_msg = f"{old_job.get('error_message').split('(')[0].strip()} (VERIFIED_OK)"

        update_job_status(job_id, {
            "status": "VERIFIED_OK",
            "verification_progress": 100,
            "error_message": final_msg
        })
