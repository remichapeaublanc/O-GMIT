"""
Module d'identification et de gestion des cartes mémoire.
O-GMIT v10.15 - Détection intelligente des scénarios

Ce module implémente la logique de détection pour tous les cas de figure:

SCÉNARIOS SUPPORTÉS:
- A: Carte nouvelle, premier import → NEW
- B: Import interrompu, reprise → RESUMABLE
- C: Carte formatée, nouvel import → NEW (anchor différent)
- D: Carte non formatée, même contenu → EXACT_MATCH (doublon)
- E: Carte non formatée, nouveaux fichiers → PARTIAL_MATCH (delta)
- F: Accumulation sur plusieurs jours → PARTIAL_MATCH (delta)
- G: Fichiers supprimés de la carte → PARTIAL_MATCH (delta des nouveaux)
- H: Deux cartes identiques (backup) → EXACT_MATCH (doublon)

WORKFLOW:
1. Calculer le hash d'ancrage (basé sur les premiers fichiers)
2. Chercher une carte connue avec le même anchor
3. Si trouvée → comparer le contenu pour détecter les changements
4. Si non trouvée → vérifier les fichiers individuels pour mode DELTA
5. Retourner le statut approprié avec les actions recommandées
"""

import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum

from files_index import (
    check_files_existence,
    get_card_by_anchor,
    get_card_files,
    compute_anchor_hash,
    add_files_to_index
)

# v10.15.2: Import pour vérifier les jobs FAILED existants
from state import find_failed_job_for_card

logger = logging.getLogger(__name__)

# v10.15.5: Seuil de tolérance pour éviter les faux positifs
# Si moins de 1% des fichiers sont identiques, on considère que c'est une nouvelle carte
# (évite les faux PARTIAL_MATCH causés par des fichiers système identiques entre cartes)
MIN_MATCH_PERCENT_FOR_PARTIAL = 1.0  # 1%

# v12.3.3: Liste des fichiers système à exclure du calcul de match
# Ces fichiers sont souvent identiques entre cartes du même type de caméra
# et causent des faux positifs PARTIAL_MATCH
SYSTEM_FILES_TO_EXCLUDE = {
    # Sony - Base de données et index
    "DATABASE.BIN",
    "MEDIAPRO.XML",
    "STATUS.BIN",
    # Sony - AVF_INFO (fichiers de calibration)
    "AVIN0001.INP",
    "AVIN0001.BNP",
    "AVIN0001.INT",
    # Sony - Structure
    "INDEX.MIF",
    "INDEX.BDM",
    "MOVIEOBJ.BDM",
    # Canon
    "CANONMSC",
    # Panasonic
    "LASTCLIP.TXT",
    # Blackmagic
    "sidecar.txt",
}


class CardStatus(Enum):
    """Statuts possibles pour une carte."""
    NEW = "NEW"                      # Carte totalement nouvelle
    EXACT_MATCH = "EXACT_MATCH"      # Doublon exact (même contenu)
    PARTIAL_MATCH = "PARTIAL_MATCH"  # Carte modifiée (mode DELTA possible)
    RESUMABLE = "RESUMABLE"          # Upload interrompu, reprise possible


@dataclass
class CardIdentityResult:
    """Résultat de l'identification d'une carte."""
    status: CardStatus
    card_id: Optional[str] = None
    anchor_hash: Optional[str] = None

    # Pour EXACT_MATCH
    previous_card: Optional[Dict] = None

    # Pour PARTIAL_MATCH (mode DELTA)
    existing_files: Optional[List[Dict]] = None
    new_files: Optional[List[Dict]] = None
    existing_count: int = 0
    new_count: int = 0

    # Pour RESUMABLE
    upload_id: Optional[str] = None
    completed_files: Optional[List[str]] = None
    resume_progress: int = 0

    # Statistiques
    total_files: int = 0
    check_time_ms: float = 0

    # Messages pour l'utilisateur
    user_message: str = ""
    user_message_type: str = "info"  # info, warning, error

    def to_dict(self) -> Dict:
        """Convertit en dictionnaire pour la réponse API."""
        result = {
            "status": self.status.value,
            "card_id": self.card_id,
            "anchor_hash": self.anchor_hash,
            "total_files": self.total_files,
            "check_time_ms": self.check_time_ms,
            "user_message": self.user_message,
            "user_message_type": self.user_message_type
        }

        if self.status == CardStatus.EXACT_MATCH:
            result["previous_card"] = self.previous_card

        elif self.status == CardStatus.PARTIAL_MATCH:
            result["existing_files_count"] = self.existing_count
            result["new_files_count"] = self.new_count
            result["new_files"] = self.new_files
            # Ne pas retourner existing_files pour économiser la bande passante

        elif self.status == CardStatus.RESUMABLE:
            result["upload_id"] = self.upload_id
            result["completed_files"] = self.completed_files
            result["resume_progress"] = self.resume_progress
            # v10.15.2: Ajouter previous_card et previous_path pour la reprise sur FAILED
            result["previous_card"] = self.previous_card
            if self.previous_card:
                result["previous_path"] = self.previous_card.get("final_path")

        return result


def identify_card(
    files: List[Dict],
    project_name: str,
    source: str = "unknown",
    check_resumable: bool = True,
    upload_id: Optional[str] = None,
    signature: Optional[str] = None
) -> CardIdentityResult:
    """
    Identifie une carte et détermine le statut approprié.

    Cette fonction implémente l'algorithme de détection multi-niveaux:
    1. Calcul du hash d'ancrage
    2. Recherche par anchor (carte connue)
    3. Vérification des fichiers individuels (mode DELTA)

    Args:
        files: Liste des fichiers de la carte avec {path, size, quick_hash}
        project_name: Nom du projet actuel
        source: Source de la requête ("pwa" ou "agent")
        check_resumable: Vérifier si un upload est en cours de reprise
        upload_id: ID d'upload existant (pour reprise)
        signature: Signature de la carte (v10.15.2 - pour détecter les jobs FAILED)

    Returns:
        CardIdentityResult avec le statut et les données associées
    """
    import time
    start_time = time.monotonic()

    if not files:
        return CardIdentityResult(
            status=CardStatus.NEW,
            total_files=0,
            user_message="Aucun fichier à transférer",
            user_message_type="warning"
        )

    # Étape 1: Calculer le hash d'ancrage
    anchor_hash = compute_anchor_hash(files)
    logger.info(f"Identification carte: anchor={anchor_hash}, {len(files)} fichiers")

    # v10.15.2: Vérifier s'il y a un job FAILED/TRANSFER_ERROR pour cette carte
    # PRIORITÉ: La reprise d'un transfert échoué a priorité sur DELTA ou DUPLICATE
    # On utilise la signature si disponible (plus fiable), sinon l'anchor_hash
    failed_job = find_failed_job_for_card(signature=signature, anchor_hash=anchor_hash)
    if failed_job:
        elapsed_ms = (time.monotonic() - start_time) * 1000
        previous_path = failed_job.get("final_path") or failed_job.get("destination_path")
        job_status = failed_job.get("status", "FAILED")

        logger.info(f"🔄 Job FAILED trouvé pour cette carte: {failed_job.get('id')} ({job_status})")

        return CardIdentityResult(
            status=CardStatus.RESUMABLE,
            card_id=failed_job.get("id"),
            anchor_hash=anchor_hash,
            previous_card={
                "job_id": failed_job.get("id"),
                "upload_id": failed_job.get("upload_id"),  # v11.5.1: Nécessaire pour reprise PWA
                "project_name": failed_job.get("project_name"),
                "cadreur": failed_job.get("cadreur"),
                "camera": failed_job.get("camera"),
                "status": job_status,
                "final_path": previous_path,
                "error_message": failed_job.get("error_message", ""),
                "progress": failed_job.get("progress", 0)
            },
            total_files=len(files),
            check_time_ms=round(elapsed_ms, 2),
            user_message=f"Transfert précédent interrompu ({job_status}). Voulez-vous reprendre ou recommencer ?",
            user_message_type="warning"
        )

    # Étape 2: Chercher une carte existante par anchor
    # v12.3.1: SIMPLIFICATION - Même anchor = même carte = EXACT_MATCH direct
    # L'anchor_hash EST la signature de la carte. Si elle correspond, c'est un doublon.
    # Pas besoin de vérifier les fichiers individuellement (plus rapide et plus fiable).
    known_card = get_card_by_anchor(anchor_hash)

    if known_card:
        # Même anchor_hash = même carte = DOUBLON
        elapsed_ms = (time.monotonic() - start_time) * 1000

        # Extraire job_id du card_id (format: job_XXX_signature)
        card_id = known_card["card_id"]
        job_id = None
        if card_id and card_id.startswith("job_"):
            parts = card_id.split("_")
            if len(parts) >= 3:
                job_id = "_".join(parts[:3])  # job_timestamp_uuid

        logger.info(f"✅ EXACT_MATCH (anchor): {card_id[:30]}... ({elapsed_ms:.1f}ms)")

        return CardIdentityResult(
            status=CardStatus.EXACT_MATCH,
            card_id=card_id,
            anchor_hash=anchor_hash,
            previous_card={
                "card_id": card_id,
                "job_id": job_id,
                "project_name": known_card.get("project_name"),
                "cadreur": known_card.get("cadreur"),
                "camera": known_card.get("camera"),
                "shoot_date": known_card.get("shoot_date"),
                "total_files": known_card.get("total_files"),
                "first_seen": known_card.get("first_seen"),
                "status": known_card.get("status")
            },
            total_files=len(files),
            existing_count=known_card.get("total_files", len(files)),
            check_time_ms=round(elapsed_ms, 2),
            user_message=_format_duplicate_message(known_card),
            user_message_type="warning"
        )

    # Étape 3: Carte non trouvée par anchor - vérifier les fichiers individuels
    # Cela permet de détecter les cas où l'utilisateur a modifié les premiers fichiers
    # v10.17.5: Filtrer par projet pour éviter les faux positifs inter-projets
    file_check = check_files_existence(files, project_name=project_name)

    existing_count = file_check["stats"]["existing_count"]
    new_count = file_check["stats"]["new_count"]
    total_count = len(files)
    elapsed_ms = (time.monotonic() - start_time) * 1000

    # v12.3.3: Exclure les fichiers système du calcul de match
    # Ces fichiers (DATABASE.BIN, MEDIAPRO.XML, etc.) sont souvent identiques entre cartes
    # du même type de caméra et causent des faux positifs PARTIAL_MATCH
    def _is_system_file(f: Dict) -> bool:
        """Vérifie si un fichier est un fichier système à exclure."""
        path = f.get("path", "") or f.get("file_path", "")
        filename = path.split("/")[-1] if "/" in path else path
        return filename in SYSTEM_FILES_TO_EXCLUDE

    # Compter les fichiers existants en excluant les fichiers système
    existing_files_list = file_check.get("existing", [])
    existing_non_system = [f for f in existing_files_list if not _is_system_file(f)]
    existing_count_filtered = len(existing_non_system)

    # Calculer le pourcentage sur les fichiers non-système uniquement
    existing_percent = (existing_count_filtered / total_count * 100) if total_count > 0 else 0

    # Log pour debug
    if existing_count != existing_count_filtered:
        excluded = existing_count - existing_count_filtered
        logger.info(
            f"📊 Exclusion fichiers système: {excluded} fichier(s) exclu(s) "
            f"({existing_count} → {existing_count_filtered} fichiers existants)"
        )

    # v12.3.3: Cas où tous les fichiers existants sont des fichiers système
    if existing_count > 0 and existing_count_filtered == 0 and new_count > 0:
        logger.info(
            f"📊 Tous les {existing_count} fichier(s) existant(s) sont des fichiers système → NEW"
        )
        return CardIdentityResult(
            status=CardStatus.NEW,
            anchor_hash=anchor_hash,
            total_files=total_count,
            new_count=total_count,
            new_files=files,
            check_time_ms=round(elapsed_ms, 2),
            user_message=f"Nouvelle carte détectée: {total_count} fichiers à transférer",
            user_message_type="info"
        )

    if existing_count_filtered > 0 and new_count > 0:
        # v10.15.5: Vérifier le seuil de tolérance (sur fichiers non-système)
        if existing_percent < MIN_MATCH_PERCENT_FOR_PARTIAL:
            # Trop peu de fichiers identiques → traiter comme nouvelle carte
            logger.info(
                f"📊 Seuil non atteint: {existing_count_filtered}/{total_count} fichiers identiques "
                f"({existing_percent:.2f}% < {MIN_MATCH_PERCENT_FOR_PARTIAL}%) → NEW"
            )
            return CardIdentityResult(
                status=CardStatus.NEW,
                anchor_hash=anchor_hash,
                total_files=total_count,
                new_count=total_count,
                new_files=files,
                check_time_ms=round(elapsed_ms, 2),
                user_message=f"Nouvelle carte détectée: {total_count} fichiers à transférer",
                user_message_type="info"
            )

        # PARTIAL_MATCH confirmé
        logger.info(
            f"📊 PARTIAL_MATCH confirmé: {existing_count_filtered}/{total_count} fichiers identiques "
            f"({existing_percent:.2f}% >= {MIN_MATCH_PERCENT_FOR_PARTIAL}%)"
        )
        return CardIdentityResult(
            status=CardStatus.PARTIAL_MATCH,
            anchor_hash=anchor_hash,
            existing_files=file_check["existing"],
            new_files=file_check["new"],
            existing_count=existing_count,
            new_count=new_count,
            total_files=total_count,
            check_time_ms=round(elapsed_ms, 2),
            user_message=_format_delta_message(existing_count, new_count),
            user_message_type="info"
        )

    elif existing_count > 0 and new_count == 0:
        # Tous les fichiers existent mais anchor différent
        # v10.15.5: Appliquer aussi le seuil ici
        if existing_percent < MIN_MATCH_PERCENT_FOR_PARTIAL:
            logger.info(
                f"📊 Seuil non atteint pour EXACT_MATCH: {existing_count}/{total_count} "
                f"({existing_percent:.2f}%) → NEW"
            )
            return CardIdentityResult(
                status=CardStatus.NEW,
                anchor_hash=anchor_hash,
                total_files=total_count,
                new_count=total_count,
                new_files=files,
                check_time_ms=round(elapsed_ms, 2),
                user_message=f"Nouvelle carte détectée: {total_count} fichiers à transférer",
                user_message_type="info"
            )

        # Peut-être structure de dossiers modifiée - vraiment un doublon
        return CardIdentityResult(
            status=CardStatus.EXACT_MATCH,
            anchor_hash=anchor_hash,
            existing_count=existing_count,
            total_files=total_count,
            check_time_ms=round(elapsed_ms, 2),
            user_message="Ces fichiers semblent déjà avoir été transférés (structure différente)",
            user_message_type="warning"
        )

    # Scénario A ou C: Carte totalement nouvelle
    return CardIdentityResult(
        status=CardStatus.NEW,
        anchor_hash=anchor_hash,
        total_files=len(files),
        new_count=len(files),
        new_files=files,
        check_time_ms=round(elapsed_ms, 2),
        user_message=f"Nouvelle carte détectée: {len(files)} fichiers à transférer",
        user_message_type="info"
    )


def register_completed_card(
    card_id: str,
    files: List[Dict],
    metadata: Dict
) -> bool:
    """
    Enregistre une carte après un transfert réussi.

    Cette fonction ajoute tous les fichiers à l'index pour
    permettre leur détection future.

    Args:
        card_id: Identifiant unique de la carte
        files: Liste des fichiers transférés
        metadata: Métadonnées {project_name, cadreur, camera, shoot_date, source}

    Returns:
        True si succès
    """
    # Ajouter le hash d'ancrage aux métadonnées
    metadata["anchor_hash"] = compute_anchor_hash(files)
    metadata["status"] = "success"

    success = add_files_to_index(files, card_id, metadata)

    if success:
        logger.info(
            f"✅ Carte enregistrée: {card_id[:16]}... "
            f"({len(files)} fichiers, anchor={metadata['anchor_hash']})"
        )

    return success


# ============================================================
# MESSAGES UTILISATEUR
# ============================================================

def _format_duplicate_message(previous_card: Dict) -> str:
    """Formate le message pour un doublon détecté."""
    project = previous_card.get("project_name", "Projet inconnu")
    cadreur = previous_card.get("cadreur", "")
    shoot_date = previous_card.get("shoot_date", "")
    status = previous_card.get("status", "")

    status_icon = "✓" if status == "success" else "✗"

    parts = [f"⚠️ DOUBLON DÉTECTÉ"]
    parts.append(f"Cette carte a déjà été transférée:")
    parts.append(f"{project} | {cadreur} | {shoot_date} {status_icon}")

    return "\n".join(parts)


def _format_delta_message(existing_count: int, new_count: int) -> str:
    """Formate le message pour le mode DELTA."""
    total = existing_count + new_count
    percent_new = round((new_count / total) * 100) if total > 0 else 0

    return (
        f"📁 FICHIERS EXISTANTS DÉTECTÉS\n"
        f"{existing_count} fichiers déjà transférés, {new_count} nouveaux ({percent_new}%)\n"
        f"Mode DELTA disponible: transférer uniquement les {new_count} nouveaux fichiers"
    )


# ============================================================
# FONCTIONS UTILITAIRES POUR LES AGENTS
# ============================================================

def get_files_to_transfer(
    identity_result: CardIdentityResult,
    user_choice: str = "AUTO"
) -> List[Dict]:
    """
    Détermine les fichiers à transférer en fonction du résultat d'identification
    et du choix de l'utilisateur.

    Args:
        identity_result: Résultat de identify_card()
        user_choice: Choix utilisateur
            - "AUTO": Comportement automatique (DELTA si possible)
            - "DELTA": Forcer le mode DELTA (nouveaux fichiers seulement)
            - "FULL": Forcer le transfert complet
            - "CANCEL": Annuler le transfert

    Returns:
        Liste des fichiers à transférer (vide si CANCEL)
    """
    if user_choice == "CANCEL":
        return []

    if identity_result.status == CardStatus.NEW:
        # Carte nouvelle: tout transférer
        return identity_result.new_files or []

    elif identity_result.status == CardStatus.EXACT_MATCH:
        if user_choice == "FULL":
            # L'utilisateur force le transfert complet
            return identity_result.new_files or []
        else:
            # Doublon: rien à transférer (sauf si forcé)
            return []

    elif identity_result.status == CardStatus.PARTIAL_MATCH:
        if user_choice == "FULL":
            # Forcer le transfert complet (re-transférer les existants)
            # Note: Cette option n'est pas recommandée mais disponible
            logger.warning("Mode FULL forcé sur PARTIAL_MATCH - re-transfert des fichiers existants")
            return identity_result.new_files or []
        else:
            # Mode DELTA: seulement les nouveaux
            return identity_result.new_files or []

    elif identity_result.status == CardStatus.RESUMABLE:
        # Reprise: fichiers non complétés
        return identity_result.new_files or []

    return []


def should_prompt_user(
    identity_result: CardIdentityResult,
    source: str = "pwa"
) -> Dict[str, Any]:
    """
    Détermine si l'utilisateur doit être invité à faire un choix.

    Args:
        identity_result: Résultat de identify_card()
        source: Source ("pwa" pour novice, "agent" pour pro)

    Returns:
        {
            "prompt_required": bool,
            "prompt_type": "duplicate" | "delta" | "resume" | None,
            "options": [liste des choix possibles],
            "default_option": choix par défaut,
            "message": message à afficher
        }
    """
    if identity_result.status == CardStatus.NEW:
        return {
            "prompt_required": False,
            "prompt_type": None,
            "options": [],
            "default_option": "AUTO",
            "message": identity_result.user_message
        }

    elif identity_result.status == CardStatus.EXACT_MATCH:
        # Toujours demander confirmation pour un doublon
        return {
            "prompt_required": True,
            "prompt_type": "duplicate",
            "options": [
                {"value": "CANCEL", "label": "Annuler", "description": "Ne pas transférer (recommandé)"},
                {"value": "FULL", "label": "Forcer la copie", "description": "Re-transférer tous les fichiers"}
            ],
            "default_option": "CANCEL",
            "message": identity_result.user_message
        }

    elif identity_result.status == CardStatus.PARTIAL_MATCH:
        if source == "agent":
            # Agent macOS (pro): mode DELTA automatique
            return {
                "prompt_required": False,
                "prompt_type": "delta",
                "options": [],
                "default_option": "DELTA",
                "message": identity_result.user_message
            }
        else:
            # PWA (novice): demander confirmation
            return {
                "prompt_required": True,
                "prompt_type": "delta",
                "options": [
                    {
                        "value": "DELTA",
                        "label": f"Transférer {identity_result.new_count} nouveaux",
                        "description": "Mode DELTA (recommandé)"
                    },
                    {"value": "CANCEL", "label": "Annuler", "description": "Ne pas transférer"}
                ],
                "default_option": "DELTA",
                "message": identity_result.user_message
            }

    elif identity_result.status == CardStatus.RESUMABLE:
        return {
            "prompt_required": True,
            "prompt_type": "resume",
            "options": [
                {"value": "RESUME", "label": "Reprendre", "description": "Continuer le transfert interrompu"},
                {"value": "RESTART", "label": "Recommencer", "description": "Repartir de zéro"},
                {"value": "CANCEL", "label": "Annuler", "description": "Ne pas transférer"}
            ],
            "default_option": "RESUME",
            "message": f"Transfert interrompu détecté ({identity_result.resume_progress}% complété)"
        }

    return {
        "prompt_required": False,
        "prompt_type": None,
        "options": [],
        "default_option": "AUTO",
        "message": ""
    }
