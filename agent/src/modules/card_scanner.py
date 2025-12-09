"""
v10.15.4: Module de scan automatique des cartes à l'insertion.

Ce module est responsable de:
1. Détecter les nouvelles cartes insérées
2. Scanner automatiquement la carte (signature + manifeste)
3. Identifier la carte via l'API (/api/cards/identify)
4. Signaler l'état de la carte au serveur (disponible, RESUME_AVAILABLE, etc.)

Le scan se fait AVANT la création d'un job dans le Dashboard, ce qui permet:
- De réutiliser un job FAILED existant au lieu d'en créer un nouveau orphelin
- D'afficher les bons boutons directement (Annuler, Nouvelle copie, Réparer)
- De ne pas créer de job tant que l'utilisateur n'a pas choisi une action
"""

import asyncio
import os
import logging
import time
import json
import xxhash
import tempfile
from typing import Dict, List, Optional, Set, Any
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)

# Constantes (partagées avec worker.py)
# v10.17.12: Harmonisation avec PWA
IGNORED_DIRS = {".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information", "$RECYCLE.BIN"}
IGNORED_FILES = {".DS_Store", ".localized", "Thumbs.db", "desktop.ini"}
IGNORED_PREFIXES = {".", "._"}  # Fichiers cachés et resource forks macOS
SAMPLE_SIZE = 1024 * 1024  # 1 MB
HASH_THRESHOLD_SIZE = 50 * 1024 * 1024  # 50 MB

# v10.15.5: Seuil de tolérance pour éviter les faux positifs
# Si moins de 1% des fichiers sont identiques, on considère que c'est une nouvelle carte
MIN_MATCH_PERCENT_FOR_PARTIAL = 1.0  # 1%


class CardScanStatus(Enum):
    """Statuts possibles après scan d'une carte.

    v10.19.5: Refactoring selon SPECIFICATIONS_NETTOYAGE_REACT.md
    - RESUME_AVAILABLE supprimé → le job FAILED reste FAILED avec source_card_available=true
    - REPAIR_AVAILABLE supprimé → le job CORRUPTED reste CORRUPTED avec source_card_available=true
    - Ces statuts sont gérés par l'API via le flag source_card_available, pas par l'agent
    """
    SCANNING = "SCANNING"           # Scan en cours
    AVAILABLE = "AVAILABLE"         # Nouvelle carte, prête pour transfert
    FAILED_JOB_FOUND = "FAILED_JOB_FOUND"  # Job FAILED existant (info seulement, pas de changement)
    DELTA_AVAILABLE = "DELTA_AVAILABLE"    # Nouveaux fichiers détectés
    DUPLICATE = "DUPLICATE"         # Doublon exact
    ERROR = "ERROR"                 # Erreur de scan


@dataclass
class CardScanResult:
    """Résultat du scan d'une carte."""
    mountpoint: str
    status: CardScanStatus
    signature: str = ""
    manifest: List[Dict] = field(default_factory=list)
    total_files: int = 0
    total_size: int = 0

    # Informations supplémentaires selon le statut
    failed_job_id: Optional[str] = None     # ID du job FAILED à reprendre
    failed_job_path: Optional[str] = None   # Chemin de destination du job FAILED
    failed_job_progress: int = 0            # Progression du job FAILED

    new_files_count: int = 0                # Nombre de nouveaux fichiers (DELTA)
    existing_files_count: int = 0           # Nombre de fichiers déjà importés
    new_files: List[Dict] = field(default_factory=list)  # Liste des nouveaux fichiers

    previous_card_id: Optional[str] = None  # ID de la carte précédente (DUPLICATE)
    # v10.17.4: Métadonnées du job original (DUPLICATE)
    previous_job_project: Optional[str] = None
    previous_job_cadreur: Optional[str] = None
    previous_job_camera: Optional[str] = None
    previous_job_date: Optional[str] = None
    previous_job_path: Optional[str] = None

    error_message: str = ""                 # Message d'erreur si ERROR
    scan_time_ms: float = 0                 # Temps de scan en ms

    def to_dict(self) -> Dict[str, Any]:
        """Convertit en dictionnaire pour envoi à l'API."""
        result = {
            "mountpoint": self.mountpoint,
            "status": self.status.value,
            "signature": self.signature,
            "total_files": self.total_files,
            "total_size": self.total_size,
            "scan_time_ms": self.scan_time_ms
        }

        # v10.19.5: FAILED_JOB_FOUND remplace RESUME_AVAILABLE et REPAIR_AVAILABLE
        if self.status == CardScanStatus.FAILED_JOB_FOUND:
            result["failed_job_id"] = self.failed_job_id
            result["failed_job_path"] = self.failed_job_path
            result["failed_job_progress"] = self.failed_job_progress

        elif self.status == CardScanStatus.DELTA_AVAILABLE:
            result["new_files_count"] = self.new_files_count
            result["existing_files_count"] = self.existing_files_count
            # Ne pas inclure new_files complet (trop volumineux)

        elif self.status == CardScanStatus.DUPLICATE:
            result["previous_card_id"] = self.previous_card_id
            # v10.17.4: Envoyer les métadonnées du job original
            result["previous_job_project"] = self.previous_job_project
            result["previous_job_cadreur"] = self.previous_job_cadreur
            result["previous_job_camera"] = self.previous_job_camera
            result["previous_job_date"] = self.previous_job_date
            result["previous_job_path"] = self.previous_job_path

        elif self.status == CardScanStatus.ERROR:
            result["error_message"] = self.error_message

        return result


class CardScanner:
    """
    Scanner de cartes avec détection automatique des insertions.

    Usage:
        scanner = CardScanner(api_client)

        # Dans la boucle principale
        while True:
            drives = get_available_drives()
            await scanner.check_new_cards(drives)
            await asyncio.sleep(2)
    """

    def __init__(self, api_notify_func=None, project_name: str = "Unknown"):
        """
        Args:
            api_notify_func: Fonction async pour notifier l'API d'un nouveau scan
            project_name: Nom du projet par défaut pour l'identification
        """
        self.api_notify_func = api_notify_func
        self.project_name = project_name

        # Cartes déjà scannées (évite de re-scanner à chaque poll)
        self._scanned_cards: Dict[str, CardScanResult] = {}

        # Cartes en cours de scan
        self._scanning_in_progress: Set[str] = set()

        # Cartes avec jobs actifs (ne pas scanner)
        self._cards_with_active_jobs: Set[str] = set()

        # Lock pour éviter les race conditions
        self._lock = asyncio.Lock()

    def set_project_name(self, project_name: str):
        """
        Met à jour le nom du projet pour les identifications futures.

        v10.17.7: Invalide aussi le cache des cartes scannées pour forcer
        un nouveau scan avec le bon project_name.
        """
        if project_name != self.project_name:
            logger.info(f"🔄 Changement de projet: {self.project_name} -> {project_name}")
            self.project_name = project_name
            # Invalider le cache pour forcer un rescan avec le bon project_name
            self._scanned_cards.clear()
            logger.info("🔄 Cache des cartes invalidé - rescan automatique")

    def mark_card_busy(self, mountpoint: str):
        """Marque une carte comme ayant un job actif (ne pas re-scanner)."""
        self._cards_with_active_jobs.add(mountpoint)

    def mark_card_free(self, mountpoint: str):
        """Libère une carte pour un nouveau scan."""
        self._cards_with_active_jobs.discard(mountpoint)
        # Supprimer le résultat précédent pour forcer un nouveau scan
        self._scanned_cards.pop(mountpoint, None)

    def get_scan_result(self, mountpoint: str) -> Optional[CardScanResult]:
        """Retourne le résultat du scan d'une carte (si disponible)."""
        return self._scanned_cards.get(mountpoint)

    def get_all_scan_results(self) -> Dict[str, CardScanResult]:
        """Retourne tous les résultats de scan disponibles."""
        return self._scanned_cards.copy()

    async def check_new_cards(self, drives: List[Dict]) -> List[CardScanResult]:
        """
        Vérifie s'il y a de nouvelles cartes à scanner.

        Args:
            drives: Liste des disques disponibles [{name, mountpoint, ...}, ...]

        Returns:
            Liste des nouveaux résultats de scan
        """
        new_results = []
        current_mountpoints = {d["mountpoint"] for d in drives}

        async with self._lock:
            # Nettoyer les cartes qui ne sont plus présentes
            for mp in list(self._scanned_cards.keys()):
                if mp not in current_mountpoints:
                    del self._scanned_cards[mp]
                    self._cards_with_active_jobs.discard(mp)

            # Scanner les nouvelles cartes
            for drive in drives:
                mountpoint = drive["mountpoint"]

                # Ignorer si déjà scannée ou en cours
                if mountpoint in self._scanned_cards:
                    continue
                if mountpoint in self._scanning_in_progress:
                    continue
                if mountpoint in self._cards_with_active_jobs:
                    continue

                # Lancer le scan de manière asynchrone
                self._scanning_in_progress.add(mountpoint)

        # Scanner en dehors du lock pour ne pas bloquer
        for drive in drives:
            mountpoint = drive["mountpoint"]
            if mountpoint in self._scanning_in_progress:
                try:
                    result = await self._scan_card(mountpoint)

                    async with self._lock:
                        self._scanned_cards[mountpoint] = result
                        self._scanning_in_progress.discard(mountpoint)

                    new_results.append(result)

                    # Notifier l'API si fonction fournie
                    if self.api_notify_func:
                        try:
                            await self.api_notify_func(result)
                        except Exception as e:
                            logger.error(f"Erreur notification API: {e}")

                except Exception as e:
                    logger.error(f"Erreur scan carte {mountpoint}: {e}")
                    async with self._lock:
                        self._scanning_in_progress.discard(mountpoint)

        return new_results

    async def _scan_card(self, mountpoint: str) -> CardScanResult:
        """
        Scanne une carte et identifie son statut.

        Args:
            mountpoint: Point de montage de la carte

        Returns:
            CardScanResult avec le statut et les informations
        """
        start_time = time.monotonic()
        logger.info(f"🔍 Scan automatique de la carte: {mountpoint}")

        result = CardScanResult(
            mountpoint=mountpoint,
            status=CardScanStatus.SCANNING
        )

        try:
            # Étape 1: Calculer la signature
            signature, total_size = await asyncio.get_running_loop().run_in_executor(
                None, lambda: self._compute_signature(mountpoint)
            )

            if not signature:
                result.status = CardScanStatus.ERROR
                result.error_message = "Impossible de calculer la signature de la carte"
                return result

            result.signature = signature
            result.total_size = total_size

            # Étape 2: Générer le manifeste
            manifest = await asyncio.get_running_loop().run_in_executor(
                None, lambda: self._generate_manifest(mountpoint)
            )

            if not manifest:
                result.status = CardScanStatus.ERROR
                result.error_message = "Impossible de scanner les fichiers de la carte"
                return result

            result.manifest = manifest
            result.total_files = len(manifest)

            # Étape 3: Identifier la carte via l'API
            identify_result = await self._identify_card(signature, manifest)

            # Étape 4: Interpréter le résultat
            self._interpret_identify_result(result, identify_result)

        except Exception as e:
            logger.error(f"Erreur lors du scan: {e}", exc_info=True)
            result.status = CardScanStatus.ERROR
            result.error_message = str(e)

        result.scan_time_ms = (time.monotonic() - start_time) * 1000
        logger.info(f"✅ Scan terminé: {result.status.value} ({result.scan_time_ms:.0f}ms)")

        return result

    def _compute_signature(self, mountpoint: str) -> tuple:
        """
        Calcule la signature d'une carte.

        Returns:
            (signature, total_size) ou (None, 0) si erreur
        """
        total_size = 0
        first_file_hash = "nohash"

        try:
            for root, dirs, files in os.walk(mountpoint):
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

                for f in files:
                    if f.startswith("."):
                        continue

                    fp = os.path.join(root, f)
                    try:
                        s = os.path.getsize(fp)
                        total_size += s

                        if first_file_hash == "nohash" and s > SAMPLE_SIZE:
                            hasher = xxhash.xxh64()
                            with open(fp, "rb") as file_obj:
                                hasher.update(file_obj.read(SAMPLE_SIZE))
                            first_file_hash = hasher.hexdigest()
                    except (OSError, IOError):
                        pass

            signature = f"{total_size}_{first_file_hash}"
            return signature, total_size

        except Exception as e:
            logger.error(f"Erreur calcul signature: {e}")
            return None, 0

    def _generate_manifest(self, mountpoint: str) -> List[Dict]:
        """
        Génère le manifeste de la carte (liste des fichiers avec hash).

        Returns:
            Liste de dictionnaires {path, size, xxhash64, mtime, method}
        """
        manifest = []

        try:
            for root, dirs, files in os.walk(mountpoint):
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

                for file_name in files:
                    # v10.17.12: Harmonisation avec PWA - utiliser IGNORED_FILES et IGNORED_PREFIXES
                    if file_name in IGNORED_FILES:
                        continue
                    if any(file_name.startswith(prefix) for prefix in IGNORED_PREFIXES):
                        continue
                    if file_name.endswith(".mhl.json"):
                        continue

                    full_path = os.path.join(root, file_name)
                    relative_path = os.path.relpath(full_path, mountpoint)

                    try:
                        stats = os.stat(full_path)
                        f_size = stats.st_size

                        # v10.17.12: Ignorer les fichiers vides (harmonisation PWA)
                        if f_size == 0:
                            logger.debug(f"Fichier vide ignoré: {file_name}")
                            continue

                        if f_size > HASH_THRESHOLD_SIZE:
                            # Gros fichiers: hash du début + fin
                            hasher = xxhash.xxh64()
                            with open(full_path, 'rb') as f:
                                hasher.update(f.read(SAMPLE_SIZE))
                                if f_size > SAMPLE_SIZE:
                                    f.seek(max(0, f_size - SAMPLE_SIZE))
                                    hasher.update(f.read(SAMPLE_SIZE))
                            q_hash = hasher.hexdigest()
                            method = "quick_v1"
                        else:
                            # v12.3.2: Petits fichiers: signature virtuelle (taille + nom uniquement)
                            # Le chemin complet est trop variable entre agents (PWA inclut le dossier
                            # racine sélectionné, l'agent macOS utilise le chemin relatif au mountpoint).
                            # Le nom de fichier seul est plus stable et suffisant car le seuil de 1%
                            # protège contre les faux positifs système.
                            hasher = xxhash.xxh64()
                            sig_data = f"{f_size}_{file_name}"  # file_name au lieu de relative_path
                            hasher.update(sig_data.encode('utf-8'))
                            q_hash = f"small_{hasher.hexdigest()}"
                            method = "virtual_sig_v3"

                        manifest.append({
                            "path": relative_path,
                            "xxhash64": q_hash,
                            "size": f_size,
                            "mtime": stats.st_mtime,
                            "method": method
                        })
                    except Exception as e:
                        logger.debug(f"Erreur lecture {file_name}: {e}")

            return manifest

        except Exception as e:
            logger.error(f"Erreur génération manifeste: {e}")
            return []

    async def _identify_card(self, signature: str, manifest: List[Dict]) -> Dict:
        """
        Identifie une carte via l'API.

        Returns:
            Résultat de l'API /api/cards/identify
        """
        from api_client import identify_card_request

        try:
            result = await asyncio.get_running_loop().run_in_executor(
                None, lambda: identify_card_request(manifest, self.project_name, signature)
            )
            return result
        except Exception as e:
            logger.error(f"Erreur identification carte: {e}")
            return {"status": "NEW"}

    def _interpret_identify_result(self, scan_result: CardScanResult, identify_result: Dict):
        """
        Interprète le résultat de l'API et met à jour le CardScanResult.

        v10.15.5: Applique le seuil de tolérance pour éviter les faux positifs.
        """
        status = identify_result.get("status", "NEW")

        if status == "NEW":
            scan_result.status = CardScanStatus.AVAILABLE

        elif status == "EXACT_MATCH":
            # v10.15.5: Vérifier le seuil - si trop peu de fichiers identiques, c'est NEW
            existing_count = identify_result.get("existing_files_count", 0)
            total_files = scan_result.total_files

            if total_files > 0:
                existing_percent = (existing_count / total_files) * 100
                if existing_percent < MIN_MATCH_PERCENT_FOR_PARTIAL:
                    logger.info(
                        f"📊 Seuil non atteint: {existing_count}/{total_files} "
                        f"({existing_percent:.2f}% < {MIN_MATCH_PERCENT_FOR_PARTIAL}%) → AVAILABLE"
                    )
                    scan_result.status = CardScanStatus.AVAILABLE
                    return

            scan_result.status = CardScanStatus.DUPLICATE
            # v12.4: CORRECTION BUG CROSS-AGENT
            # ---------------------------------
            # Problème: L'API peut retourner previous_card=None (pas absent, mais None)
            # dans le cas EXACT_MATCH "fichiers existent mais anchor différent"
            # (card_identity.py lignes 367-375).
            #
            # Cause: dict.get("key", {}) retourne None si la clé EXISTE avec valeur None
            # (le default {} n'est utilisé que si la clé est ABSENTE).
            #
            # Impact sans correction: prev_card.get("job_id") crashe avec
            # "'NoneType' object has no attribute 'get'", l'exception est catchée
            # et le scan retourne ERROR au lieu de DUPLICATE.
            #
            # Impact avec correction: Si previous_card=None, on utilise {} et les
            # métadonnées seront None. Le Dashboard affichera "Carte déjà transférée"
            # avec des champs vides mais l'utilisateur pourra quand même choisir
            # "Nouvelle copie quand même".
            #
            # Cas nominal: Si previous_card est un dict valide, `{...} or {}` = `{...}`.
            # Aucun changement de comportement pour les cas qui fonctionnaient.
            #
            # ROLLBACK: Si cette correction cause un problème inattendu, remettre:
            # prev_card = identify_result.get("previous_card", {})
            prev_card = identify_result.get("previous_card") or {}
            scan_result.previous_card_id = prev_card.get("job_id")
            # v10.17.4: Récupérer les métadonnées du job original
            scan_result.previous_job_project = prev_card.get("project_name")
            scan_result.previous_job_cadreur = prev_card.get("cadreur")
            scan_result.previous_job_camera = prev_card.get("camera")
            scan_result.previous_job_date = prev_card.get("shoot_date")
            # Le chemin final n'est pas dans previous_card, on le reconstruit si possible
            # ou on laisse l'API le chercher via le job_id

        elif status == "PARTIAL_MATCH":
            # v10.15.5: Vérifier le seuil - si trop peu de fichiers identiques, c'est NEW
            existing_count = identify_result.get("existing_files_count", 0)
            new_files_count = identify_result.get("new_files_count", 0)
            total_files = scan_result.total_files

            if total_files > 0:
                existing_percent = (existing_count / total_files) * 100
                if existing_percent < MIN_MATCH_PERCENT_FOR_PARTIAL:
                    logger.info(
                        f"📊 Seuil non atteint: {existing_count}/{total_files} "
                        f"({existing_percent:.2f}% < {MIN_MATCH_PERCENT_FOR_PARTIAL}%) → AVAILABLE"
                    )
                    scan_result.status = CardScanStatus.AVAILABLE
                    return

            scan_result.status = CardScanStatus.DELTA_AVAILABLE
            scan_result.new_files_count = new_files_count
            scan_result.existing_files_count = existing_count
            scan_result.new_files = identify_result.get("new_files", [])

        elif status == "RESUMABLE":
            # v10.19.5: L'agent informe seulement, il ne change pas le statut du job
            # L'API gère source_card_available sur le job FAILED/CORRUPTED existant
            # v12.4: Même correction défensive que EXACT_MATCH (voir commentaire ci-dessus)
            prev_card = identify_result.get("previous_card") or {}
            prev_job_id = prev_card.get("job_id")
            prev_job_status = prev_card.get("status", "FAILED")

            scan_result.status = CardScanStatus.FAILED_JOB_FOUND
            logger.info(f"📋 Job {prev_job_status} existant détecté: {prev_job_id}")
            logger.info(f"📋 L'API va mettre source_card_available=true sur ce job")

            scan_result.failed_job_id = prev_job_id
            scan_result.failed_job_path = identify_result.get("previous_path") or prev_card.get("final_path")
            scan_result.failed_job_progress = prev_card.get("progress", 0)

        else:
            # Statut inconnu, considérer comme nouvelle carte
            logger.warning(f"Statut d'identification inconnu: {status}")
            scan_result.status = CardScanStatus.AVAILABLE


# Instance globale pour utilisation dans main.py
_card_scanner: Optional[CardScanner] = None


def get_card_scanner() -> CardScanner:
    """Retourne l'instance globale du CardScanner."""
    global _card_scanner
    if _card_scanner is None:
        _card_scanner = CardScanner()
    return _card_scanner


def init_card_scanner(api_notify_func=None, project_name: str = "Unknown") -> CardScanner:
    """Initialise le CardScanner global."""
    global _card_scanner
    _card_scanner = CardScanner(api_notify_func, project_name)
    return _card_scanner
