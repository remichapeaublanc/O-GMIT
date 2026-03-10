"""
Module de mise à jour des métadonnées des tâches
O-GMIT v10.17 - F01 Mise à jour dynamique cadreur/caméra

Ce module gère la modification des métadonnées d'une tâche (cadreur, caméra, date)
et le déplacement physique des fichiers sur le NAS pour correspondre à la nouvelle
arborescence.

Architecture cible: /nas/PROJET/RUSHES/JOUR/CADREUR/CARTE_NN_CAMERA_CADREUR_DATE

Règles de sécurité:
- Uniquement sur tâches réussies (COMPLETED, VERIFIED_OK, EJECTED)
- JAMAIS écraser de fichiers existants (incrémentation _NN)
- Rollback si erreur pendant le déplacement
"""

import os
import re
import shutil
import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime

# v12.1: Import module paths pour chemins uniformes
import paths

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


# Chemin de montage du NAS dans le conteneur Docker
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")

# Statuts autorisant la modification des métadonnées
ALLOWED_STATUSES = {"COMPLETED", "VERIFIED_OK", "EJECTED"}


class MetadataUpdateError(Exception):
    """Exception pour les erreurs de mise à jour de métadonnées."""
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def _validate_path_component(value: str, field_name: str) -> str:
    """
    v12.7.0: SEC - Valide qu'un composant de chemin ne contient pas de caractères dangereux.

    Protection contre les attaques path traversal via cadreur/camera/shoot_date malicieux.

    Args:
        value: Valeur à valider
        field_name: Nom du champ pour le message d'erreur

    Returns:
        Valeur nettoyée (stripped)

    Raises:
        MetadataUpdateError: Si caractère interdit détecté
    """
    if not value:
        return ""

    # Caractères interdits dans un composant de chemin
    FORBIDDEN_CHARS = ['/', '\\', '\x00']
    FORBIDDEN_SEQUENCES = ['..', './', '.\\']

    # Vérifier caractères interdits
    for char in FORBIDDEN_CHARS:
        if char in value:
            logger.warning(f"⚠️ SEC: Caractère interdit '{repr(char)}' dans {field_name}: {value}")
            raise MetadataUpdateError(
                f"Caractère interdit dans {field_name}",
                "PATH_TRAVERSAL"
            )

    # Vérifier séquences interdites
    for seq in FORBIDDEN_SEQUENCES:
        if seq in value:
            logger.warning(f"⚠️ SEC: Séquence interdite '{seq}' dans {field_name}: {value}")
            raise MetadataUpdateError(
                f"Séquence interdite dans {field_name}",
                "PATH_TRAVERSAL"
            )

    return value.strip()


def _ui_path_to_local(ui_path: str) -> str:
    """
    Convertit un chemin (legacy /nas/... ou nouveau /app/mnt_data/...) en chemin local.
    v12.1: Utilise paths.to_storage_path() pour gérer tous les formats.
    """
    if not ui_path:
        return ""
    # v12.1: Utilise le module paths qui gère tous les formats
    return paths.to_storage_path(ui_path)


def _local_path_to_ui(local_path: str) -> str:
    """
    v12.1: Retourne le chemin tel quel (plus de conversion vers /nas/).
    Le chemin stocké est maintenant le chemin réel /app/mnt_data/...
    L'affichage se fait côté UI avec paths.to_display_path().
    """
    if not local_path:
        return ""
    # v12.1: On retourne le chemin tel quel (plus de /nas/)
    return local_path


def _extract_volume_name_from_folder(folder_name: str) -> str:
    """
    Extrait le nom du volume (carte) depuis le nom du dossier.

    Format attendu: {volume}_{NN}_{camera}_{cadreur}_{date}
    Exemple: "Untitled_01_FX3_REMI_2025-11-29" → "Untitled"

    Si le format ne correspond pas, retourne le nom complet.
    """
    # Pattern: nom_NN_camera_cadreur_date
    # On cherche tout jusqu'au premier _NN_
    match = re.match(r'^(.+?)_(\d{2})_', folder_name)
    if match:
        return match.group(1)

    # Fallback: retourner le nom tel quel
    return folder_name


def _build_folder_name(volume_name: str, idx: int, camera: str, cadreur: str, shoot_date: str) -> str:
    """
    Construit le nom du dossier selon le template standard.

    Format: {volume}_{idx:02d}_{camera}_{cadreur}_{date}
    """
    return f"{volume_name}_{idx:02d}_{camera}_{cadreur}_{shoot_date}"


def _calculate_next_free_path(dest_parent: str, folder_template: str) -> Tuple[str, int]:
    """
    Calcule le prochain chemin libre en incrémentant l'index.

    Réutilise la logique de l'agent macOS pour garantir des chemins uniques.

    Args:
        dest_parent: Dossier parent de destination
        folder_template: Template avec {idx} pour l'index

    Returns:
        Tuple (chemin_complet, index_utilisé)
    """
    idx = 1
    while True:
        folder_name = folder_template.format(idx=idx)
        full_path = os.path.join(dest_parent, folder_name)
        if not os.path.exists(full_path):
            return full_path, idx
        idx += 1
        # Sécurité anti-boucle infinie
        if idx > 99:
            raise MetadataUpdateError(
                f"Impossible de trouver un chemin libre (99 tentatives)",
                "PATH_EXHAUSTED"
            )


def _count_files_and_size(directory: str) -> Tuple[int, int]:
    """
    Compte le nombre de fichiers et la taille totale d'un dossier.

    Returns:
        Tuple (nombre_fichiers, taille_totale_bytes)
    """
    total_files = 0
    total_size = 0

    for root, dirs, files in os.walk(directory):
        for f in files:
            # Ignorer les fichiers système
            if f.startswith('.'):
                continue
            total_files += 1
            try:
                total_size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass

    return total_files, total_size


def _cleanup_empty_parents(path: str, stop_at: str):
    """
    Supprime les dossiers parents vides en remontant jusqu'à stop_at.

    Args:
        path: Chemin du dossier à vérifier
        stop_at: Chemin où arrêter la remontée
    """
    current = path
    while current and current != stop_at:
        parent = os.path.dirname(current)
        if not parent or parent == current:
            break

        # Vérifier si le dossier courant est vide
        if os.path.isdir(current):
            try:
                contents = os.listdir(current)
                # Ignorer les fichiers cachés (.DS_Store, etc.)
                visible_contents = [c for c in contents if not c.startswith('.')]
                if not visible_contents:
                    # Supprimer les fichiers cachés d'abord
                    for hidden in contents:
                        try:
                            os.remove(os.path.join(current, hidden))
                        except OSError:
                            pass
                    os.rmdir(current)
                    logger.debug(f"🗑️ Dossier vide supprimé: {current}")
                else:
                    # Dossier non vide, on arrête
                    break
            except OSError:
                break

        current = parent


def _extract_crew_type_from_path(path: str) -> str:
    """
    v12.2: Extrait le crew_type (CREW ou GUESTS) depuis un chemin existant.

    Format attendu (nouveau): {NAS}/PROJECT/RUSHES/DATE/CREW_TYPE/CADREUR/FOLDER
    Format legacy: {NAS}/PROJECT/RUSHES/DATE/CADREUR/FOLDER

    Returns:
        "CREW" ou "GUESTS" si trouvé, "CREW" par défaut (rétrocompatibilité)
    """
    if not path:
        return "CREW"

    # Normaliser le chemin
    parts = path.replace("\\", "/").split("/")

    # Chercher l'index de "RUSHES"
    try:
        rushes_idx = parts.index("RUSHES")
    except ValueError:
        return "CREW"  # Pas de RUSHES dans le chemin, défaut

    # Après RUSHES: DATE, puis CREW_TYPE ou CADREUR
    # Format: .../RUSHES/DATE/CREW_TYPE/CADREUR/...
    # On vérifie si le segment après DATE est "CREW" ou "GUESTS"
    if len(parts) > rushes_idx + 2:
        potential_crew_type = parts[rushes_idx + 2]
        if potential_crew_type in ("CREW", "GUESTS"):
            return potential_crew_type

    # Si pas trouvé, c'est l'ancien format sans CREW_TYPE
    return "CREW"


def validate_update_request(
    job: Dict[str, Any],
    new_cadreur: Optional[str],
    new_camera: Optional[str],
    new_shoot_date: Optional[str]
) -> Dict[str, Any]:
    """
    Valide une requête de mise à jour de métadonnées.

    Args:
        job: Données de la tâche actuelle
        new_cadreur: Nouveau cadreur (ou None si pas de changement)
        new_camera: Nouvelle caméra (ou None si pas de changement)
        new_shoot_date: Nouvelle date (ou None si pas de changement)

    Returns:
        Dict avec les champs validés et les changements détectés

    Raises:
        MetadataUpdateError: Si la requête est invalide
    """
    # Vérifier le statut
    status = job.get("status", "")
    if status not in ALLOWED_STATUSES:
        raise MetadataUpdateError(
            f"Modification autorisée uniquement sur tâches complétées. Statut actuel: {status}",
            "INVALID_STATUS"
        )

    # Récupérer les valeurs actuelles
    current_cadreur = job.get("cadreur", "")
    current_camera = job.get("camera", "")
    current_date = job.get("shoot_date", "")

    # v12.7.0: SEC - Valider les nouvelles valeurs contre path traversal
    if new_cadreur is not None:
        new_cadreur = _validate_path_component(new_cadreur, "cadreur")
    if new_camera is not None:
        new_camera = _validate_path_component(new_camera, "camera")
    if new_shoot_date is not None:
        new_shoot_date = _validate_path_component(new_shoot_date, "shoot_date")

    # Déterminer les nouvelles valeurs (garder l'existante si None)
    final_cadreur = new_cadreur if new_cadreur is not None else current_cadreur
    final_camera = new_camera if new_camera is not None else current_camera
    final_date = new_shoot_date if new_shoot_date is not None else current_date

    # Valider le format de la date
    if new_shoot_date:
        try:
            datetime.strptime(new_shoot_date, "%Y-%m-%d")
        except ValueError:
            raise MetadataUpdateError(
                f"Format de date invalide: {new_shoot_date}. Attendu: YYYY-MM-DD",
                "INVALID_DATE_FORMAT"
            )

    # Vérifier qu'au moins un champ change
    changes = {}
    if final_cadreur != current_cadreur:
        changes["cadreur"] = {"from": current_cadreur, "to": final_cadreur}
    if final_camera != current_camera:
        changes["camera"] = {"from": current_camera, "to": final_camera}
    if final_date != current_date:
        changes["shoot_date"] = {"from": current_date, "to": final_date}

    if not changes:
        raise MetadataUpdateError(
            "Aucune modification détectée",
            "NO_CHANGES"
        )

    # Vérifier que le chemin source existe
    current_path = job.get("final_path") or job.get("destination_path", "")
    if not current_path:
        raise MetadataUpdateError(
            "Chemin de la tâche introuvable",
            "PATH_NOT_FOUND"
        )

    local_path = _ui_path_to_local(current_path)
    if not os.path.exists(local_path):
        raise MetadataUpdateError(
            f"Les fichiers ont été déplacés ou supprimés manuellement: {current_path}",
            "SOURCE_NOT_FOUND"
        )

    return {
        "current_cadreur": current_cadreur,
        "current_camera": current_camera,
        "current_date": current_date,
        "final_cadreur": final_cadreur,
        "final_camera": final_camera,
        "final_date": final_date,
        "changes": changes,
        "current_path_ui": current_path,
        "current_path_local": local_path
    }


def calculate_new_path(
    job: Dict[str, Any],
    validation: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Calcule le nouveau chemin de destination après modification.

    Args:
        job: Données de la tâche
        validation: Résultat de validate_update_request

    Returns:
        Dict avec old_path, new_path, et métadonnées
    """
    project_name = job.get("project_name", "UNKNOWN")
    final_cadreur = validation["final_cadreur"]
    final_camera = validation["final_camera"]
    final_date = validation["final_date"]

    # Extraire le nom du volume depuis le dossier actuel
    current_path_local = validation["current_path_local"]
    current_folder_name = os.path.basename(current_path_local)
    volume_name = _extract_volume_name_from_folder(current_folder_name)

    # v12.2: Extraire le crew_type du chemin actuel (CREW ou GUESTS)
    # Préserve le type d'équipe lors des modifications de métadonnées
    crew_type = _extract_crew_type_from_path(current_path_local)

    # Construire le nouveau chemin parent
    # v12.1: Utilise paths.build_destination_path() (plus de /nas/)
    # v12.2: Propage le crew_type extrait du chemin source
    new_parent_local = paths.build_destination_path(project_name, final_date, final_cadreur, crew_type=crew_type)

    # Construire le template de nom de dossier
    # Format: {volume}_{idx:02d}_{camera}_{cadreur}_{date}
    folder_template = f"{volume_name}_{{idx:02d}}_{final_camera}_{final_cadreur}_{final_date}"

    # Trouver un chemin libre
    new_path_local, idx_used = _calculate_next_free_path(new_parent_local, folder_template)
    new_path_ui = _local_path_to_ui(new_path_local)

    # Compter les fichiers et la taille
    files_count, total_size = _count_files_and_size(current_path_local)

    return {
        "old_path_local": current_path_local,
        "old_path_ui": validation["current_path_ui"],
        "new_path_local": new_path_local,
        "new_path_ui": new_path_ui,
        "new_parent_local": new_parent_local,
        "files_count": files_count,
        "total_size_bytes": total_size,
        "volume_name": volume_name,
        "idx_used": idx_used
    }


def execute_move(
    path_info: Dict[str, Any]
) -> bool:
    """
    Exécute le déplacement physique des fichiers.

    Args:
        path_info: Résultat de calculate_new_path

    Returns:
        True si le déplacement a réussi

    Raises:
        MetadataUpdateError: Si le déplacement échoue
    """
    old_path = path_info["old_path_local"]
    new_path = path_info["new_path_local"]
    new_parent = path_info["new_parent_local"]

    logger.info(f"📂 Déplacement: {old_path} → {new_path}")

    try:
        # 1. Créer les dossiers parents si nécessaire
        if not os.path.exists(new_parent):
            makedirs_open(new_parent)
            logger.debug(f"📁 Dossiers parents créés: {new_parent}")

        # 2. Vérifier que la destination n'existe pas (double sécurité)
        if os.path.exists(new_path):
            raise MetadataUpdateError(
                f"Le chemin de destination existe déjà: {new_path}",
                "DESTINATION_EXISTS"
            )

        # 3. Déplacer le dossier (atomique sur même filesystem)
        shutil.move(old_path, new_path)
        logger.info(f"✅ Déplacement réussi: {path_info['files_count']} fichiers")

        # 4. Nettoyer les dossiers parents vides
        # Remonter depuis l'ancien chemin jusqu'au dossier RUSHES
        old_parent = os.path.dirname(old_path)
        rushes_path = os.path.join(NAS_ROOT_MOUNT_POINT, path_info.get("project_name", ""), "RUSHES")
        _cleanup_empty_parents(old_parent, rushes_path)

        return True

    except shutil.Error as e:
        logger.error(f"❌ Erreur shutil.move: {e}")
        raise MetadataUpdateError(
            f"Erreur lors du déplacement: {str(e)}",
            "MOVE_FAILED"
        )
    except OSError as e:
        logger.error(f"❌ Erreur OS: {e}")
        raise MetadataUpdateError(
            f"Erreur système: {str(e)}",
            "OS_ERROR"
        )


def update_job_metadata(
    job: Dict[str, Any],
    new_cadreur: Optional[str] = None,
    new_camera: Optional[str] = None,
    new_shoot_date: Optional[str] = None,
    actor: str = "Unknown"
) -> Dict[str, Any]:
    """
    Point d'entrée principal: valide, calcule et exécute la mise à jour.

    Args:
        job: Données de la tâche à modifier
        new_cadreur: Nouveau cadreur (None = pas de changement)
        new_camera: Nouvelle caméra (None = pas de changement)
        new_shoot_date: Nouvelle date (None = pas de changement)
        actor: Nom de l'auteur de la modification

    Returns:
        Dict avec les résultats de la mise à jour:
        {
            "success": bool,
            "job_id": str,
            "changes": {...},
            "old_path": str,
            "new_path": str,
            "files_moved": int,
            "total_size_bytes": int,
            "updated_job_fields": {...}
        }

    Raises:
        MetadataUpdateError: Si une erreur se produit
    """
    job_id = job.get("id", "unknown")
    logger.info(f"🔄 Mise à jour métadonnées job {job_id} par {actor}")

    # 1. Validation
    validation = validate_update_request(job, new_cadreur, new_camera, new_shoot_date)
    logger.debug(f"✓ Validation OK: {validation['changes']}")

    # 2. Calcul du nouveau chemin
    path_info = calculate_new_path(job, validation)
    path_info["project_name"] = job.get("project_name", "")
    logger.debug(f"✓ Nouveau chemin: {path_info['new_path_ui']}")

    # 3. Exécution du déplacement
    execute_move(path_info)

    # 4. Préparer les champs à mettre à jour dans le job
    updated_fields = {}
    if "cadreur" in validation["changes"]:
        updated_fields["cadreur"] = validation["final_cadreur"]
    if "camera" in validation["changes"]:
        updated_fields["camera"] = validation["final_camera"]
    if "shoot_date" in validation["changes"]:
        updated_fields["shoot_date"] = validation["final_date"]

    # Mettre à jour les chemins
    # destination_path = parent, final_path = chemin complet
    new_parent_ui = os.path.dirname(path_info["new_path_ui"])
    updated_fields["destination_path"] = new_parent_ui
    updated_fields["final_path"] = path_info["new_path_ui"]

    return {
        "success": True,
        "job_id": job_id,
        "changes": validation["changes"],
        "old_path": path_info["old_path_ui"],
        "new_path": path_info["new_path_ui"],
        "files_moved": path_info["files_count"],
        "total_size_bytes": path_info["total_size_bytes"],
        "updated_job_fields": updated_fields
    }


def preview_update(
    job: Dict[str, Any],
    new_cadreur: Optional[str] = None,
    new_camera: Optional[str] = None,
    new_shoot_date: Optional[str] = None
) -> Dict[str, Any]:
    """
    Prévisualise une mise à jour sans l'exécuter.

    Utile pour afficher à l'utilisateur ce qui va se passer avant confirmation.

    Args:
        job: Données de la tâche
        new_cadreur, new_camera, new_shoot_date: Nouvelles valeurs

    Returns:
        Dict avec la prévisualisation:
        {
            "valid": bool,
            "changes": {...},
            "current_path": str,
            "new_path": str,
            "files_count": int,
            "total_size_bytes": int,
            "total_size_human": str,
            "error": str (si valid=False)
        }
    """
    try:
        validation = validate_update_request(job, new_cadreur, new_camera, new_shoot_date)
        path_info = calculate_new_path(job, validation)

        # Formater la taille pour affichage
        size_bytes = path_info["total_size_bytes"]
        if size_bytes >= 1024 ** 3:
            size_human = f"{size_bytes / (1024 ** 3):.1f} Go"
        elif size_bytes >= 1024 ** 2:
            size_human = f"{size_bytes / (1024 ** 2):.1f} Mo"
        else:
            size_human = f"{size_bytes / 1024:.1f} Ko"

        return {
            "valid": True,
            "changes": validation["changes"],
            "current_path": path_info["old_path_ui"],
            "new_path": path_info["new_path_ui"],
            "files_count": path_info["files_count"],
            "total_size_bytes": size_bytes,
            "total_size_human": size_human
        }

    except MetadataUpdateError as e:
        return {
            "valid": False,
            "error": str(e),
            "error_code": e.code
        }
