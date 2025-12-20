import asyncio
import os
import logging
import signal
import datetime
import re
import subprocess
import time
import json
import xxhash
import tempfile
import shutil
import math
from typing import Optional, List, Dict

from api_client import (
    update_job_status,
    send_verification_request,
    send_reverify_request,
    check_duplicate_request,
    get_state_from_api,
    identify_card_request,
    register_card_request
)

# v10.15.4: Import optionnel du card_scanner pour marquer carte busy/free
try:
    from modules.card_scanner import get_card_scanner
    _CARD_SCANNER_AVAILABLE = True
except ImportError:
    _CARD_SCANNER_AVAILABLE = False

logger = logging.getLogger(__name__)

NAS_LOCAL_MOUNT = os.environ.get("NAS_LOCAL_MOUNT", "/Volumes/O-GMIT_Data")
RSYNC_BIN = shutil.which("rsync") or "/usr/bin/rsync"

# --- CONSTANTES ---
# v10.17.12: Harmonisation avec PWA et card_scanner.py
IGNORED_DIRS = {".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information", "$RECYCLE.BIN"}
IGNORED_FILES = {".DS_Store", ".localized", "Thumbs.db", "desktop.ini"}
IGNORED_PREFIXES = {".", "._"}  # Fichiers cachés et resource forks macOS
SAMPLE_SIZE = 1024 * 1024  # 1 MB
HASH_THRESHOLD_SIZE = 50 * 1024 * 1024

# --- RETRY AUTOMATIQUE (v10.15) ---
MAX_RETRIES = 3
RETRY_DELAY_BASE = 5  # secondes
RETRY_BACKOFF = 2     # multiplicateur

# --- TIMEOUT RSYNC (v12.8.0) ---
# Timeout d'inactivité : si rsync ne produit aucune sortie pendant ce délai, on le considère bloqué
RSYNC_INACTIVITY_TIMEOUT = 300  # 5 minutes (suffisant pour les gros fichiers sur réseau lent)

# --- ALGORITHME ETA (v10.17.11) ---
# Refonte basée sur tests du 2025-12-01 (Sessions 1-3)
SMOOTHING_ALPHA = 0.15          # Réactivité 3x (était 0.05)
MIN_SAMPLE_INTERVAL = 0.5
WARMUP_SAMPLES = 10
PESSIMISM_BASE = 0.3            # Moins pessimiste (était 0.5)
PESSIMISM_START = 0.5           # Début moins extrême (était 1.0)
ETA_SMOOTHING = 0.15            # Lissage ETA plus réactif (était 0.05)
RAMP_START = 0.7                # Début moins réduit (était 0.4)
END_FACTOR_MAX = 1.3            # +30% en fin de transfert


# --- EXCEPTIONS POUR RETRY (v10.15) ---
class RsyncRecoverableError(Exception):
    """Erreurs qui peuvent être résolues par retry (réseau, timeout)."""
    pass


class RsyncFatalError(Exception):
    """Erreurs qui ne peuvent pas être résolues (carte éjectée, corruption)."""
    pass


class RobustEtaEstimator:
    def __init__(self):
        self.last_update_time = time.monotonic()
        self.last_bytes = 0
        self.avg_speed = 0.0
        self.var_speed = 0.0
        self.sample_count = 0
        self.display_eta_seconds = None

    def update(self, current_bytes, total_bytes) -> str:
        now = time.monotonic()
        dt = now - self.last_update_time

        if dt < MIN_SAMPLE_INTERVAL and self.sample_count > 0:
            return self._format_output()

        delta_bytes = current_bytes - self.last_bytes
        if delta_bytes < 0: delta_bytes = 0

        instant_speed = delta_bytes / dt if dt > 0 else 0.0

        self.sample_count += 1
        if self.sample_count <= WARMUP_SAMPLES:
            self.avg_speed = instant_speed
            self.last_update_time = now
            self.last_bytes = current_bytes
            return "Calcul..."

        diff = instant_speed - self.avg_speed
        incr = SMOOTHING_ALPHA * diff
        new_avg_speed = self.avg_speed + incr

        new_var_speed = (1.0 - SMOOTHING_ALPHA) * self.var_speed + \
                        (SMOOTHING_ALPHA * diff * (instant_speed - new_avg_speed))

        self.avg_speed = new_avg_speed
        self.var_speed = new_var_speed

        progress = current_bytes / total_bytes if total_bytes > 0 else 0
        if progress > 1: progress = 1

        # v10.17.11: Plafonner sigma pour éviter ETA erratiques (petits fichiers)
        sigma = math.sqrt(self.var_speed) if self.var_speed > 0 else 0
        sigma = min(sigma, self.avg_speed * 0.5)  # sigma max = 50% de la vitesse moyenne

        dynamic_k = PESSIMISM_BASE + (PESSIMISM_START * ((1.0 - progress) ** 2))
        pessimistic_speed = self.avg_speed - (dynamic_k * sigma)

        # v10.17.11: Ramp factor moins agressif au début
        if progress < 0.2:
            ramp_factor = RAMP_START + (progress * (1.0 - RAMP_START) / 0.2)  # 0.7 à 1.0
            pessimistic_speed *= ramp_factor

        pessimistic_speed = max(pessimistic_speed, 10_000)

        remaining_bytes = total_bytes - current_bytes
        if remaining_bytes < 0: remaining_bytes = 0

        raw_eta = remaining_bytes / pessimistic_speed

        # v10.17.11: Facteur de fin pour éviter l'optimisme excessif
        if progress > 0.8:
            end_factor = 1.0 + ((END_FACTOR_MAX - 1.0) * ((progress - 0.8) / 0.2))
            raw_eta *= end_factor

        # v10.17.11: Limiter l'ETA max raisonnable (basé sur 10 MB/s minimum)
        max_reasonable_eta = remaining_bytes / (10 * 1024 * 1024)
        raw_eta = min(raw_eta, max_reasonable_eta)

        # v10.17.11: Lissage ETA plus réactif
        if self.display_eta_seconds is None:
            self.display_eta_seconds = raw_eta
        else:
            self.display_eta_seconds = (self.display_eta_seconds * (1.0 - ETA_SMOOTHING)) + (raw_eta * ETA_SMOOTHING)

        self.last_update_time = now
        self.last_bytes = current_bytes

        return self._format_output()

    def _format_output(self):
        if self.display_eta_seconds is None: return "Calcul..."
        seconds = int(self.display_eta_seconds)
        if seconds > 86400: return "> 24h"

        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        if h > 0: return f"{h}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"


class AsyncRsyncWorker:
    def __init__(self, job: dict):
        self.job = job
        self.job_id = job["id"]
        self.source = job["drive_mountpoint"]
        self.proc = None
        self.pgid = None
        self.is_paused = False
        self.stop_waiting_event = asyncio.Event()
        self.temp_mhl_path = None
        self.card_signature = None

        self.eta_estimator = RobustEtaEstimator()
        self.total_source_size = 0

        # v10.15: Mode DELTA et retry
        self.manifest: List[Dict] = []  # Liste complète des fichiers
        self.files_to_transfer: List[Dict] = []  # Fichiers à transférer (peut être filtré en DELTA)
        self.delta_mode = False  # True si on transfère seulement les nouveaux fichiers
        self.retry_count = 0
        self.delta_files_list_path = None  # Fichier temporaire pour --files-from

        # v10.17.2: Tracker la dernière progression connue pour l'envoyer en cas d'erreur
        self.last_known_progress = 0

        # v11.1.3: Flag pour distinguer arrêt volontaire (CANCELLED) vs interruption (FAILED)
        self.cancelled_by_user = False

        # v10.18: Offset pour reprise - taille des fichiers déjà copiés
        self.bytes_already_copied = 0

        # v12.1: Conversion des chemins serveur vers chemin relatif
        # L'API peut envoyer /nas/... (legacy) ou /app/mnt_data/... (nouveau)
        server_path_raw = job["destination_path"]
        if server_path_raw.startswith("/app/mnt_data/"):
            # Nouveau format Docker: /app/mnt_data/PROJECT/RUSHES/...
            self.rel_root_path = server_path_raw[len("/app/mnt_data/"):]
        elif server_path_raw.startswith("/app/mnt_data"):
            self.rel_root_path = server_path_raw[len("/app/mnt_data"):].lstrip("/")
        elif server_path_raw.startswith("/nas/"):
            # Legacy format: /nas/PROJECT/RUSHES/...
            self.rel_root_path = server_path_raw[5:]
        elif server_path_raw.startswith("/nas"):
            self.rel_root_path = server_path_raw[4:].lstrip("/")
        else:
            # Chemin relatif déjà
            self.rel_root_path = server_path_raw.lstrip("/")

        raw_volume_name = os.path.basename(self.source)
        match = re.match(r"^(.*?) \d+$", raw_volume_name)
        clean_vol_name = match.group(1) if match else raw_volume_name

        shoot_date = job.get("shoot_date", datetime.date.today().strftime("%Y-%m-%d"))
        self.folder_template = f"{clean_vol_name}_{{idx:02d}}_{job['camera']}_{job['cadreur']}_{shoot_date}"

        self.dest_root_local = os.path.join(NAS_LOCAL_MOUNT, self.rel_root_path)
        self.destination = None
        self.final_path_for_ui = None

    def _calculate_next_free_path(self):
        idx = 1
        while True:
            folder_name = self.folder_template.format(idx=idx)
            full_path = os.path.join(self.dest_root_local, folder_name)
            if not os.path.exists(full_path):
                return full_path
            idx += 1

    def _local_to_ui_path(self, local_path):
        """v12.1: Convertit chemin local vers format serveur (/app/mnt_data/...)"""
        if local_path.startswith(NAS_LOCAL_MOUNT):
            rel = os.path.relpath(local_path, NAS_LOCAL_MOUNT)
            # v12.1: Utiliser le nouveau format /app/mnt_data/ au lieu de /nas/
            return f"/app/mnt_data/{rel}"
        return local_path

    def _ui_to_local_path(self, ui_path):
        """v12.1: Convertit chemin serveur vers chemin local macOS"""
        # SEC-01: Protection contre path traversal
        rel = None

        # v12.1: Nouveau format /app/mnt_data/...
        if ui_path.startswith("/app/mnt_data/"):
            rel = ui_path[len("/app/mnt_data/"):]
        elif ui_path.startswith("/app/mnt_data"):
            rel = ui_path[len("/app/mnt_data"):].lstrip("/")
        # Legacy format /nas/...
        elif ui_path.startswith("/nas/"):
            rel = ui_path[5:]
        elif ui_path.startswith("/nas"):
            rel = ui_path[4:].lstrip("/")

        if rel is not None:
            # Normaliser et vérifier que le chemin ne sort pas du NAS
            full_path = os.path.normpath(os.path.join(NAS_LOCAL_MOUNT, rel))
            if not full_path.startswith(os.path.normpath(NAS_LOCAL_MOUNT)):
                logger.error(f"⚠️ Path traversal détecté: {ui_path}")
                raise ValueError(f"Path traversal attempt detected: {ui_path}")
            return full_path
        return ui_path

    def _calculate_already_copied_size(self, dest_path: str) -> int:
        """
        v10.18: Calcule la taille totale des fichiers déjà copiés sur la destination.
        Utilisé en mode RESUME pour ajuster la barre de progression.

        Returns:
            Taille en octets des fichiers existants sur la destination
        """
        if not dest_path or not os.path.exists(dest_path):
            return 0

        total_copied = 0
        try:
            for root, dirs, files in os.walk(dest_path):
                # Filtrer les dossiers ignorés
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith('.')]

                for filename in files:
                    # Ignorer fichiers système et cachés
                    if filename in IGNORED_FILES:
                        continue
                    if any(filename.startswith(p) for p in IGNORED_PREFIXES):
                        continue
                    if filename.endswith('.mhl.json'):
                        continue

                    filepath = os.path.join(root, filename)
                    try:
                        total_copied += os.path.getsize(filepath)
                    except OSError:
                        pass

            logger.info(f"📊 Fichiers déjà copiés: {total_copied / (1024*1024*1024):.2f} Go")
            return total_copied

        except Exception as e:
            logger.warning(f"Erreur calcul taille existante: {e}")
            return 0

    def _compute_card_signature(self) -> str:
        logger.info("Calcul de la signature et Taille Totale...")
        total_size = 0
        first_file_hash = "nohash"
        try:
            for root, dirs, files in os.walk(self.source):
                # v10.17.12: Filtrer dossiers ignorés et cachés (harmonisation)
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not any(d.startswith(p) for p in IGNORED_PREFIXES)]
                for f in files:
                    # v10.17.12: Filtrer fichiers ignorés, préfixes et fichiers vides
                    if f in IGNORED_FILES:
                        continue
                    if any(f.startswith(p) for p in IGNORED_PREFIXES):
                        continue
                    fp = os.path.join(root, f)
                    try:
                        s = os.path.getsize(fp)
                        # v10.17.12: Ignorer fichiers vides (harmonisation PWA)
                        if s == 0:
                            logger.debug(f"Fichier vide ignoré: {f}")
                            continue
                        total_size += s
                        if first_file_hash == "nohash" and s > SAMPLE_SIZE:
                            hasher = xxhash.xxh64()
                            with open(fp, "rb") as file_obj:
                                hasher.update(file_obj.read(SAMPLE_SIZE))
                            first_file_hash = hasher.hexdigest()
                    except (OSError, IOError) as e:
                        # STAB-02: Log l'erreur au lieu de l'ignorer silencieusement
                        logger.debug(f"Erreur lecture fichier {fp}: {e}")
                        pass

            self.total_source_size = total_size
            sig = f"{total_size}_{first_file_hash}"
            logger.info(f"Signature : {sig} (Taille: {total_size} octets)")
            return sig
        except Exception as e:
            logger.error(f"Erreur signature : {e}")
            return f"ERROR_{time.time()}"

    def _generate_quick_manifest(self) -> Optional[str]:
        logger.info(f"Generation du Manifeste RAPIDE pour {self.source}")
        manifest: List[Dict[str, str]] = []
        try:
            with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.mhl.json') as tmp_file:
                self.temp_mhl_path = tmp_file.name

            for root, dirs, files in os.walk(self.source):
                # v10.17.12: Filtrer dossiers ignorés et cachés (harmonisation)
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not any(d.startswith(p) for p in IGNORED_PREFIXES)]
                for file_name in files:
                    # v10.17.12: Filtrer fichiers ignorés, préfixes et fichiers MHL
                    if file_name in IGNORED_FILES:
                        continue
                    if any(file_name.startswith(p) for p in IGNORED_PREFIXES):
                        continue
                    if file_name.endswith(".mhl.json"):
                        continue
                    full_path = os.path.join(root, file_name)
                    relative_path = os.path.relpath(full_path, self.source)
                    try:
                        stats = os.stat(full_path)
                        f_size = stats.st_size

                        # v10.17.12: Ignorer fichiers vides (harmonisation PWA)
                        if f_size == 0:
                            logger.debug(f"Fichier vide ignoré: {file_name}")
                            continue

                        if f_size > HASH_THRESHOLD_SIZE:
                            # Gros fichiers: hash du début + fin (lecture disque)
                            hasher = xxhash.xxh64()
                            with open(full_path, 'rb') as f:
                                hasher.update(f.read(SAMPLE_SIZE))
                                if f_size > SAMPLE_SIZE:
                                    f.seek(max(0, f_size - SAMPLE_SIZE))
                                    hasher.update(f.read(SAMPLE_SIZE))
                            q_hash = hasher.hexdigest()
                            method = "quick_v1"
                        else:
                            # Petits fichiers: signature virtuelle (taille + nom de fichier)
                            # v12.3.2: Harmonisé avec PWA et serveur - nom de fichier uniquement
                            # Le chemin relatif varie entre agents, le nom est stable
                            hasher = xxhash.xxh64()
                            sig_data = f"{f_size}_{file_name}"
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
                        logger.error(f"Erreur lecture {file_name}: {e}")

            mhl_data = {
                "source_mountpoint": self.source, "created_at": datetime.datetime.now().isoformat(),
                "method": "smart_v9_2", "files": manifest,
                "signature": self.card_signature
            }
            with open(self.temp_mhl_path, 'w') as f:
                json.dump(mhl_data, f, indent=4)
            return self.temp_mhl_path
        except Exception as e:
            logger.error(f"Erreur generation Manifeste: {e}")
            return None

    def _parse_rsync_line(self, line):
        try:
            parts = line.split()
            if len(parts) < 3: return None, None, None

            bytes_clean = re.sub(r'[^\d]', '', parts[0])
            if not bytes_clean: return None, None, None
            current_bytes = int(bytes_clean)

            match_pct = re.search(r'(\d+)%', line)
            percent = int(match_pct.group(1)) if match_pct else 0

            match_spd = re.search(r'(\d+[.,]?\d*)\s?([KMG]B/s)', line, re.IGNORECASE)
            speed = self._format_speed_french(match_spd) if match_spd else "N/A"

            return current_bytes, percent, speed
        except Exception:
            return None, None, None

    def _format_speed_french(self, match) -> str:
        """Convertit la vitesse rsync (ex: 300,49MB/s) en format français (ex: 300.5 Mo/s)."""
        try:
            # Extraire le nombre (peut contenir , ou .)
            num_str = match.group(1).replace(',', '.')
            value = float(num_str)
            # Extraire l'unité (KB/s, MB/s, GB/s)
            unit = match.group(2).upper()
            # Convertir en unité française avec une décimale
            unit_map = {'KB/S': 'Ko/s', 'MB/S': 'Mo/s', 'GB/S': 'Go/s'}
            french_unit = unit_map.get(unit, unit)
            return f"{value:.1f} {french_unit}"
        except Exception:
            return match.group(0)  # Fallback: retourner tel quel

    async def _read_stream_until_cr(self, stream, inactivity_timeout: float = None):
        """
        v12.8.0: Ajout timeout d'inactivité pour détecter rsync bloqué.
        Si aucune donnée n'est reçue pendant inactivity_timeout secondes, lève asyncio.TimeoutError.
        """
        buffer = bytearray()
        timeout = inactivity_timeout or RSYNC_INACTIVITY_TIMEOUT
        while True:
            try:
                # v12.8.0: Timeout sur chaque lecture - détecte rsync bloqué
                chunk = await asyncio.wait_for(stream.read(1), timeout=timeout)
                if not chunk:
                    if buffer: yield buffer.decode('utf-8', errors='replace')
                    break
                if chunk == b'\r' or chunk == b'\n':
                    if buffer:
                        yield buffer.decode('utf-8', errors='replace').strip()
                        buffer.clear()
                else:
                    buffer.extend(chunk)
            except asyncio.TimeoutError:
                # v12.8.0: Aucune donnée reçue pendant timeout secondes - rsync probablement bloqué
                logger.error(f"⚠️ Timeout rsync: aucune donnée reçue depuis {timeout}s")
                raise
            except (asyncio.CancelledError, asyncio.IncompleteReadError, UnicodeDecodeError) as e:
                # STAB-02: Gerer proprement les erreurs de lecture stream
                logger.debug(f"Fin lecture stream rsync: {type(e).__name__}")
                break

    def _cleanup_temp_resources(self):
        """AGT-M05: Nettoyage des ressources temporaires."""
        if self.temp_mhl_path and os.path.exists(self.temp_mhl_path):
            try:
                os.remove(self.temp_mhl_path)
                logger.debug(f"AGT-M05: Fichier temp supprime: {self.temp_mhl_path}")
            except OSError as e:
                logger.debug(f"AGT-M05: Impossible de supprimer {self.temp_mhl_path}: {e}")
            self.temp_mhl_path = None

        # v10.15: Nettoyer le fichier delta si présent
        if self.delta_files_list_path and os.path.exists(self.delta_files_list_path):
            try:
                os.remove(self.delta_files_list_path)
                logger.debug(f"Fichier delta supprimé: {self.delta_files_list_path}")
            except OSError:
                pass
            self.delta_files_list_path = None

    def _classify_rsync_error(self, return_code: int, stderr: str) -> Exception:
        """
        v10.15: Classifie l'erreur rsync en récupérable ou fatale.

        Returns:
            RsyncRecoverableError ou RsyncFatalError selon le type d'erreur
        """
        # Erreurs fatales (ne pas retry)
        if "Device not configured" in stderr:
            return RsyncFatalError("Carte éjectée pendant le transfert")
        if "No such file or directory" in stderr and self.source in stderr:
            return RsyncFatalError("Carte source introuvable (éjectée?)")
        if return_code == 11:  # File vanished
            return RsyncFatalError("Fichier disparu (carte éjectée?)")
        if return_code == 28:  # No space left
            return RsyncFatalError("Espace disque insuffisant sur le NAS")
        if return_code == 5:  # I/O error
            if "Input/output error" in stderr:
                return RsyncFatalError("Erreur I/O - carte corrompue ou éjectée")

        # Erreurs récupérables (retry possible)
        if return_code == 12:  # Protocol error
            return RsyncRecoverableError("Erreur protocole réseau - retry possible")
        if return_code == 30:  # Timeout
            return RsyncRecoverableError("Timeout réseau - retry possible")
        if return_code == 35:  # Connection refused
            return RsyncRecoverableError("Connexion refusée (NAS redémarré?) - retry possible")
        if return_code == 10:  # Connection unexpectedly closed
            return RsyncRecoverableError("Connexion interrompue - retry possible")
        if return_code == 23:  # Partial transfer
            # Erreur partielle: peut être réseau ou I/O
            if "Connection" in stderr or "connection" in stderr:
                return RsyncRecoverableError("Transfert partiel (réseau) - retry possible")
            return RsyncRecoverableError("Transfert partiel - retry possible")

        # Par défaut: récupérable
        return RsyncRecoverableError(f"Rsync code {return_code} - retry possible")

    def _build_rsync_command(self, mode: str = "STANDARD") -> List[str]:
        """
        v10.15: Construit la commande rsync selon le mode.
        v10.17.12: Ajout exclusion préfixes (fichiers cachés, resource forks)

        Args:
            mode: "STANDARD", "RESUME", ou "DELTA"

        Returns:
            Liste des arguments de la commande rsync
        """
        rsync_flags = ["-av", "--info=progress2", "--outbuf=L", "--no-inc-recursive", "--exclude", "*.mhl.json"]

        for d in IGNORED_DIRS:
            rsync_flags.extend(["--exclude", d])
        for f in IGNORED_FILES:
            rsync_flags.extend(["--exclude", f])
        # v10.17.12: Exclure fichiers par préfixe (cachés et resource forks)
        for p in IGNORED_PREFIXES:
            rsync_flags.extend(["--exclude", f"{p}*"])

        if mode == "RESUME":
            # v11.1.2: Optimisation RESUME - suppression de --no-whole-file et --size-only
            # qui causaient des lectures I/O inutiles sur les fichiers partiels.
            # --partial seul laisse rsync utiliser son algorithme optimal :
            # - Fichiers complets skippés par taille+mtime (rapide)
            # - Fichiers partiels recopiés entièrement (sûr pour l'intégrité)
            rsync_flags.extend(["--partial", "--inplace", "-i"])

        elif mode == "DELTA" and self.delta_files_list_path:
            # Mode DELTA: utiliser --files-from pour ne copier que les nouveaux fichiers
            # IMPORTANT: --relative (-R) conserve la structure des répertoires
            # --no-relative copie les fichiers à plat (BUG corrigé v10.15.1)
            rsync_flags.extend([
                "--files-from", self.delta_files_list_path,
                "--relative"  # Conserver la structure relative des répertoires
            ])
            logger.info(f"🆕 Mode DELTA: {len(self.files_to_transfer)} fichiers à transférer")

        return [RSYNC_BIN] + rsync_flags + [f"{self.source.rstrip('/')}/", self.destination]

    def _prepare_delta_files_list(self) -> bool:
        """
        v10.15: Prépare le fichier de liste pour --files-from en mode DELTA.

        Returns:
            True si le fichier a été créé avec succès
        """
        if not self.files_to_transfer:
            logger.warning("Aucun fichier à transférer en mode DELTA")
            return False

        try:
            with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='_delta.txt') as f:
                for file_info in self.files_to_transfer:
                    path = file_info.get("path", "")
                    if path:
                        f.write(path + '\n')
                self.delta_files_list_path = f.name

            logger.info(f"Fichier delta créé: {self.delta_files_list_path} ({len(self.files_to_transfer)} fichiers)")
            return True

        except Exception as e:
            logger.error(f"Erreur création fichier delta: {e}")
            return False

    async def run(self):
        """
        v10.15.4: Méthode principale avec support DELTA, retry automatique et pré-scan.
        v12.7.0: Correction fuite mémoire - libération systématique manifests dans finally.

        Scénarios supportés:
        - A: Nouvelle carte → transfert complet
        - B: Transfert interrompu → reprise (RESUME)
        - C: Carte formatée → nouvelle carte
        - D: Même contenu (doublon) → prompt utilisateur
        - E: Nouveaux fichiers ajoutés → mode DELTA
        - F: Accumulation sur plusieurs jours → mode DELTA
        - G: Fichiers supprimés → transfert ce qui reste
        - H: Cartes identiques (backup) → doublon détecté
        """
        logger.info(f"Job {self.job_id} : Démarrage Analyse v10.15.4...")

        # v10.15.4: Marquer la carte comme occupée (empêche le re-scan)
        if _CARD_SCANNER_AVAILABLE:
            try:
                card_scanner = get_card_scanner()
                card_scanner.mark_card_busy(self.source)
                logger.debug(f"Carte {self.source} marquée comme occupée")
            except Exception as e:
                logger.debug(f"Impossible de marquer la carte: {e}")

        try:
            await self._run_internal()
        finally:
            # v12.7.0: CORRECTION FUITE MÉMOIRE - Libération systématique
            # Le manifest peut contenir des milliers d'entrées (~2MB pour 5000 fichiers)
            # Il DOIT être libéré même en cas d'erreur/annulation
            if self.manifest is not None:
                logger.debug(f"💾 Libération mémoire manifeste ({len(self.manifest)} fichiers)")
                self.manifest = None
            if self.files_to_transfer is not None:
                self.files_to_transfer = None

            # Nettoyage fichiers temporaires
            self._cleanup_temp_resources()

            # v10.15.4: Libérer la carte quand le job est terminé
            if _CARD_SCANNER_AVAILABLE:
                try:
                    card_scanner = get_card_scanner()
                    card_scanner.mark_card_free(self.source)
                    logger.debug(f"Carte {self.source} libérée")
                except Exception as e:
                    logger.debug(f"Impossible de libérer la carte: {e}")

    async def _run_internal(self):
        """Logique interne du worker (extraite pour le try/finally)."""
        # v10.15.4: Essayer d'utiliser le pré-scan si disponible
        prescan_result = None
        if _CARD_SCANNER_AVAILABLE:
            try:
                card_scanner = get_card_scanner()
                prescan_result = card_scanner.get_scan_result(self.source)
                if prescan_result:
                    logger.info(f"📋 Utilisation du pré-scan: {prescan_result.status.value}, {prescan_result.total_files} fichiers")
            except Exception as e:
                logger.debug(f"Pré-scan non disponible: {e}")

        # Étape 1: Calculer la signature de la carte (utiliser pré-scan si disponible)
        await self._report_status("RUNNING",
                                  progress=0,
                                  speed="Analyse carte...",
                                  eta="Calcul...")

        if prescan_result and prescan_result.signature:
            self.card_signature = prescan_result.signature
            self.total_source_size = prescan_result.total_size
            logger.info(f"⚡ Signature récupérée du pré-scan: {self.card_signature}")
        else:
            self.card_signature = self._compute_card_signature()

        # Étape 2: Scanner la carte et générer le manifeste
        await self._report_status("RUNNING",
                                  progress=0,
                                  speed="Scan fichiers...",
                                  eta="Calcul...",
                                  signature=self.card_signature)

        # v10.15.4: Utiliser le manifeste du pré-scan si disponible
        if prescan_result and prescan_result.manifest:
            self.manifest = prescan_result.manifest
            logger.info(f"⚡ Manifeste récupéré du pré-scan: {len(self.manifest)} fichiers")
            # Créer un fichier MHL temporaire quand même pour la vérification finale
            mhl_temp_path = self._generate_quick_manifest()
        else:
            mhl_temp_path = self._generate_quick_manifest()
            if not mhl_temp_path:
                await self._report_status("FAILED", error="Erreur lors du scan de la carte.")
                return

            # Charger le manifeste pour l'identification
            try:
                with open(self.temp_mhl_path, 'r') as f:
                    mhl_data = json.load(f)
                self.manifest = mhl_data.get("files", [])
            except Exception as e:
                logger.error(f"Erreur lecture manifeste: {e}")
                await self._report_status("FAILED", error="Erreur lecture manifeste.")
                return

        if not self.manifest:
            await self._report_status("FAILED", error="Carte vide ou illisible.")
            return

        logger.info(f"📋 Manifeste: {len(self.manifest)} fichiers, signature: {self.card_signature}")

        # v10.15.4: Vérifier si le job démarre déjà avec un statut d'action utilisateur
        # Cela arrive quand l'utilisateur a choisi une action depuis le Dashboard
        # après que le scan automatique ait détecté un cas spécial
        initial_status = self.job.get("status", "PENDING")
        mode = "STANDARD"
        project_name = self.job.get("project_name", "Unknown")

        # v10.18: Traiter RUNNING avec final_path comme une reprise automatique
        # Cas: agent reconnecté après déconnexion avec un job qui était en cours
        # Le job a déjà un final_path et une progression, on reprend comme pour RESUME
        if initial_status == "RUNNING" and self.job.get("final_path"):
            logger.info(f"🔄 Job RUNNING détecté avec final_path existant - traitement comme reprise automatique")
            initial_status = "RESUME"  # Traiter comme un RESUME

        if initial_status == "RESUME":
            # L'utilisateur a cliqué "Réparer" sur un job RESUME_AVAILABLE
            # OU reprise automatique après reconnexion agent (v10.18)
            # On passe directement en mode RESUME sans refaire l'identification
            prev_path = self.job.get("final_path") or self.job.get("destination_path")
            prev_progress = self.job.get("progress", 0)

            if prev_path:
                logger.info(f"🔧 Démarrage direct en mode RESUME: {prev_path} ({prev_progress}%)")
                mode = "RESUME"
                # v12.1: Convertir le chemin serveur en chemin local macOS
                # Le serveur peut envoyer /nas/... (legacy) ou /app/mnt_data/... (nouveau)
                self.destination = self._ui_to_local_path(prev_path)
                self.final_path_for_ui = self._local_to_ui_path(self.destination)
                logger.debug(f"📂 Chemin converti: {prev_path} -> {self.destination}")

                # v10.18: Calculer la taille totale de la source pour avoir une progression correcte
                self._compute_card_signature()  # Calcule total_source_size
                logger.info(f"📊 Taille totale source: {self.total_source_size / (1024*1024*1024):.2f} Go")

                # v10.18: Calculer la taille des fichiers déjà copiés pour ajuster la progression
                self.bytes_already_copied = self._calculate_already_copied_size(self.destination)
                if self.bytes_already_copied > 0:
                    pct_done = (self.bytes_already_copied / self.total_source_size * 100) if self.total_source_size > 0 else 0
                    logger.info(f"📊 Reprise avec offset: {self.bytes_already_copied / (1024*1024*1024):.2f} Go déjà copiés ({pct_done:.0f}%)")

                await self._report_status("RUNNING",
                                          progress=prev_progress,
                                          speed="Reprise en cours...",
                                          eta="Calcul...",
                                          error_message="")
            else:
                logger.warning("⚠️ Mode RESUME mais pas de chemin précédent, bascule en STANDARD")

        elif initial_status == "FORCE_NEW":
            # L'utilisateur a cliqué "Nouvelle copie"
            logger.info("🆕 Démarrage direct en mode STANDARD (FORCE_NEW)")
            mode = "STANDARD"
            self.files_to_transfer = self.manifest

        elif initial_status == "DELTA":
            # L'utilisateur a cliqué "Nouveaux uniquement"
            # On doit récupérer la liste des nouveaux fichiers depuis le pré-scan
            logger.info("🆕 Démarrage direct en mode DELTA")
            mode = "DELTA"
            self.delta_mode = True
            if prescan_result and prescan_result.new_files:
                self.files_to_transfer = prescan_result.new_files
                logger.info(f"📦 {len(self.files_to_transfer)} fichiers à transférer (depuis pré-scan)")
            else:
                # Fallback: on doit refaire l'identification pour obtenir les fichiers
                logger.warning("⚠️ Pas de pré-scan avec new_files, refaire l'identification")
                initial_status = "PENDING"  # Force l'identification normale

        # v10.19.6: Vérifier si prescan_validated=true
        # Selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md (Règle N°1):
        # - L'agent ne prend JAMAIS de décision
        # - Si prescan_validated=true, le Dashboard a déjà validé → transfert direct
        # - L'agent exécute, il ne décide pas
        prescan_validated = self.job.get("prescan_validated", False)

        if prescan_validated:
            # Le Dashboard a validé la création, pas de re-identification
            logger.info("🆕 Démarrage direct (prescan_validated=true)")
            mode = "STANDARD"
            self.files_to_transfer = self.manifest
            self._skip_identification = True

        elif initial_status == "REVERIFY":
            # v10.18.2: Re-vérification après CORRUPTED
            # On recalcule le manifest et on l'envoie au serveur
            logger.info("🔄 Mode REVERIFY: recalcul du manifest et envoi au serveur")
            await self._handle_reverify_mode()
            return  # Le worker a fini son travail (le serveur fera la suite)

        elif initial_status == "REPAIR_NEEDED":
            # v10.18.2: Réparation de fichiers corrompus confirmés
            # Le serveur a identifié les fichiers à recopier
            corrupted_files = self.job.get("corrupted_files", [])
            if not corrupted_files:
                logger.error("❌ REPAIR_NEEDED mais pas de liste de fichiers corrompus")
                await self._report_status("FAILED", error="Pas de fichiers à réparer")
                return
            logger.info(f"🔧 Mode REPAIR: {len(corrupted_files)} fichiers à recopier")
            await self._handle_repair_mode(corrupted_files)
            return  # Le worker a fini son travail

        # v10.19.6: Refactoring selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md
        # Règle N°1: "Le Serveur décide, l'Agent obéit"
        # Règle N°3: "Toutes les décisions sont prises AVANT la création du job"
        #
        # Si on arrive ici sans prescan_validated ou delta_mode, c'est un job legacy
        # ou une anomalie. L'agent doit procéder avec un transfert STANDARD.
        skip_ident = getattr(self, '_skip_identification', False)

        if not skip_ident and initial_status not in ["RESUME", "FORCE_NEW", "DELTA", "REVERIFY", "REPAIR_NEEDED"]:
            # v10.19.6: Vérifier delta_mode (le Dashboard a décidé de faire un DELTA)
            if self.job.get("delta_mode", False) and not self.files_to_transfer:
                # Le Dashboard a créé un job DELTA mais on n'a pas encore la liste des fichiers
                # Faire l'identification pour obtenir la liste des nouveaux fichiers
                logger.info("📋 Mode DELTA demandé, identification pour obtenir les nouveaux fichiers...")

                identify_result = await asyncio.get_running_loop().run_in_executor(
                    None, lambda: identify_card_request(self.manifest, project_name, self.card_signature)
                )

                card_status = identify_result.get("status", "NEW")
                logger.info(f"🔍 Identification DELTA: {card_status}")

                if card_status == "PARTIAL_MATCH":
                    new_files = identify_result.get("new_files", [])
                    if new_files:
                        mode = "DELTA"
                        self.files_to_transfer = new_files
                        self.delta_mode = True
                        logger.info(f"🆕 Mode DELTA: {len(new_files)} fichiers à transférer")
                    else:
                        # Pas de nouveaux fichiers, tout est déjà copié
                        logger.info("✅ Aucun nouveau fichier à transférer (tout existe déjà)")
                        await self._report_status("VERIFIED_OK",
                                                  progress=100,
                                                  error_message="Aucun nouveau fichier à transférer")
                        return
                elif card_status == "NEW":
                    # Carte nouvelle alors qu'on attendait DELTA - copier tout
                    logger.warning("⚠️ delta_mode mais carte NEW, bascule en STANDARD")
                    mode = "STANDARD"
                    self.files_to_transfer = self.manifest
                else:
                    # EXACT_MATCH ou autre - tout existe déjà
                    logger.info(f"✅ Carte {card_status}, rien à transférer")
                    await self._report_status("VERIFIED_OK",
                                              progress=100,
                                              error_message=f"Carte déjà sauvegardée ({card_status})")
                    return
            else:
                # Job sans prescan_validated ni delta_mode - transfert STANDARD
                # C'est probablement un job legacy ou créé par API directe
                mode = "STANDARD"
                self.files_to_transfer = self.manifest
                logger.info("✨ Transfert complet (mode STANDARD)")

        # Étape 5: Préparer la destination
        # v10.19.7: Le serveur fournit final_path, l'agent l'utilise directement
        # Selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md: "Le Serveur décide, l'Agent obéit"
        if mode != "RESUME":
            # Utiliser le final_path fourni par le serveur
            server_final_path = self.job.get("final_path")
            if server_final_path:
                # v12.1: Convertir le chemin serveur en chemin local macOS
                # Le serveur peut envoyer /nas/... (legacy) ou /app/mnt_data/... (nouveau)
                self.destination = self._ui_to_local_path(server_final_path)
                self.final_path_for_ui = self._local_to_ui_path(self.destination)
                logger.info(f"📂 Destination (fournie par serveur): {server_final_path} -> {self.destination}")
            else:
                # Fallback pour compatibilité avec anciens jobs sans final_path
                # Ce cas ne devrait plus arriver après v10.19.7
                logger.warning("⚠️ Pas de final_path dans le job, calcul local (legacy)")
                self.destination = self._calculate_next_free_path()
                self.final_path_for_ui = self._local_to_ui_path(self.destination)
                logger.info(f"📂 Destination (calculée localement): {self.destination}")

        # Préparer le mode DELTA si nécessaire (AVANT l'envoi du statut)
        if mode == "DELTA":
            if not self._prepare_delta_files_list():
                logger.warning("Impossible de préparer DELTA, bascule en STANDARD")
                mode = "STANDARD"
                self.delta_mode = False
            else:
                # Recalculer la taille à transférer pour l'ETA
                self.total_source_size = sum(f.get("size", 0) for f in self.files_to_transfer)
                logger.info(f"📦 DELTA: {len(self.files_to_transfer)} fichiers, {self.total_source_size} octets")

        # v12.4: Envoyer total_files et total_size APRÈS préparation DELTA
        # En mode DELTA, afficher uniquement les fichiers à transférer (cohérent avec PWA)
        # En mode STANDARD, afficher tous les fichiers du manifest
        if self.delta_mode and self.files_to_transfer:
            total_files_count = len(self.files_to_transfer)
        else:
            total_files_count = len(self.manifest) if self.manifest else 0

        await self._report_status("RUNNING",
                                  final_path=self.final_path_for_ui,
                                  total_files=total_files_count,
                                  total_size=self.total_source_size)

        # Créer le répertoire destination
        try:
            os.makedirs(self.destination, exist_ok=True)
        except PermissionError:
            await self._report_status("FAILED", error=f"❌ Destination inaccessible: {self.destination}. Vérifiez le montage SMB.")
            return
        except FileNotFoundError:
            await self._report_status("FAILED", error=f"❌ Chemin introuvable: {self.destination}. Volume NAS non monté?")
            return
        except OSError as e:
            await self._report_status("FAILED", error=f"❌ Erreur accès: {e}")
            return

        # Étape 6: Exécuter rsync avec retry automatique
        cmd = self._build_rsync_command(mode)

        transfer_success = False
        self.retry_count = 0

        while self.retry_count <= MAX_RETRIES:
            try:
                return_code, stderr = await self._execute_rsync(cmd)

                if return_code == 0 or return_code == 24:
                    # Succès
                    transfer_success = True
                    break

                elif return_code in [20, -15, -2, -9]:
                    # v11.1.3: Distinguer arrêt volontaire (CANCELLED) vs interruption (FAILED)
                    # Si la source n'existe plus, c'est que la carte a été retirée
                    if not os.path.exists(self.source):
                        logger.warning(f"⚠️ Source disparue: {self.source} - carte retirée?")
                        await self._report_status("FAILED", error="Carte retirée pendant le transfert")
                    elif self.cancelled_by_user:
                        # Arrêt volontaire via bouton "Annuler" du dashboard
                        logger.info(f"🛑 Transfert annulé volontairement par l'utilisateur")
                        await self._report_status("CANCELLED", error="Annulé par l'utilisateur")
                    else:
                        # Interruption inattendue (signal externe, crash, etc.)
                        logger.warning(f"⚠️ Transfert interrompu de manière inattendue (code {return_code})")
                        await self._report_status("FAILED", error="Transfert interrompu")
                    return

                else:
                    # Classifier l'erreur
                    error = self._classify_rsync_error(return_code, stderr)

                    if isinstance(error, RsyncFatalError):
                        # Erreur fatale - pas de retry
                        logger.error(f"❌ Erreur fatale: {error}")
                        await self._report_status("FAILED", error=str(error))
                        return

                    elif isinstance(error, RsyncRecoverableError):
                        # Erreur récupérable - retry possible
                        self.retry_count += 1

                        if self.retry_count > MAX_RETRIES:
                            await self._report_status("FAILED",
                                                      error=f"Échec après {MAX_RETRIES} tentatives: {error}")
                            return

                        delay = RETRY_DELAY_BASE * (RETRY_BACKOFF ** (self.retry_count - 1))
                        logger.warning(f"⚠️ Retry {self.retry_count}/{MAX_RETRIES} dans {delay}s: {error}")

                        await self._report_status("RETRYING",
                                                  error_message=f"Tentative {self.retry_count}/{MAX_RETRIES}...",
                                                  progress=self.eta_estimator.sample_count > 0 and
                                                           int((self.eta_estimator.last_bytes / self.total_source_size) * 100) or 0)

                        await asyncio.sleep(delay)

                        # Reconstruire la commande en mode RESUME pour reprendre
                        cmd = self._build_rsync_command("RESUME")

            except asyncio.CancelledError:
                await self.stop()
                return

            except Exception as e:
                logger.error(f"Erreur inattendue rsync: {e}")
                self.retry_count += 1
                if self.retry_count > MAX_RETRIES:
                    await self._report_status("FAILED", error=f"Erreur: {e}")
                    return
                await asyncio.sleep(RETRY_DELAY_BASE)

        if not transfer_success:
            await self._report_status("FAILED", error="Échec du transfert.")
            return

        # Étape 7: Transfert réussi
        # v10.15.1: Envoyer le nombre de fichiers transférés
        files_transferred = len(self.files_to_transfer) if self.files_to_transfer else len(self.manifest)
        logger.info(f"✅ Copie terminée: {files_transferred} fichiers transférés.")
        await self._report_status("TRANSFER_COMPLETE",
                                  progress=100,
                                  verification_progress=0,
                                  final_path=self.final_path_for_ui,
                                  files_count=files_transferred,
                                  eta="")

        # Étape 8: Envoyer le manifeste pour vérification
        # v10.15.1: En mode DELTA, vérifier seulement les fichiers transférés
        if self.temp_mhl_path and os.path.exists(self.temp_mhl_path):
            try:
                with open(self.temp_mhl_path, 'r') as f:
                    mhl_data = json.load(f)

                if not isinstance(mhl_data, dict) or "files" not in mhl_data:
                    raise ValueError("MHL structure invalide")

                # En mode DELTA, remplacer la liste des fichiers par ceux effectivement transférés
                if self.delta_mode and self.files_to_transfer:
                    logger.info(f"📋 Mode DELTA: vérification de {len(self.files_to_transfer)} fichiers (sur {len(mhl_data['files'])} total)")
                    mhl_data["files"] = self.files_to_transfer
                    mhl_data["delta_mode"] = True

                await asyncio.get_running_loop().run_in_executor(
                    None, lambda: send_verification_request(self.job_id, mhl_data)
                )
            except Exception as e:
                # v12.4: CORRECTION A-04 - Ne pas ignorer l'échec d'envoi MHL
                # Sans vérification, les fichiers corrompus ne seront pas détectés
                logger.error(f"❌ Erreur envoi MHL: {e}")
                await self._report_status("FAILED", error=f"Échec vérification: {e}")
                return
        else:
            # v12.4: Pas de MHL = pas de vérification possible
            logger.warning("⚠️ Pas de fichier MHL - vérification impossible")
            await self._report_status("FAILED", error="Fichier MHL manquant - vérification impossible")
            return

        # Étape 9: Enregistrer la carte dans l'index (v10.15)
        try:
            card_id = f"{self.job_id}_{self.card_signature[:16]}"
            register_success = await asyncio.get_running_loop().run_in_executor(
                None, lambda: register_card_request(
                    card_id=card_id,
                    files=self.manifest,
                    project_name=project_name,
                    cadreur=self.job.get("cadreur", "Unknown"),
                    camera=self.job.get("camera", "Unknown"),
                    shoot_date=self.job.get("shoot_date", datetime.date.today().strftime("%Y-%m-%d"))
                )
            )
            if register_success:
                logger.info(f"✅ Carte enregistrée: {len(self.manifest)} fichiers indexés")
            else:
                logger.warning(f"⚠️ Enregistrement carte échoué (serveur a retourné erreur)")
        except Exception as e:
            logger.warning(f"⚠️ Enregistrement carte échoué: {e}")

        # v12.7.0: Nettoyage mémoire déplacé dans finally de run()
        # (Libération systématique même en cas d'erreur/annulation)

        # Attendre ordre final (éjection)
        logger.info("Attente ordre final...")
        while not self.stop_waiting_event.is_set():
            try:
                await asyncio.wait_for(self.stop_waiting_event.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass

    async def _execute_rsync(self, cmd: List[str]) -> tuple:
        """
        v10.15: Exécute rsync et retourne (return_code, stderr).
        v10.18: Ajuste la progression en mode RESUME pour tenir compte des fichiers déjà copiés.
        v12.8.0: Ajout timeout d'inactivité pour éviter les workers zombies.
        """
        self.proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True
        )
        self.pgid = os.getpgid(self.proc.pid)
        last_update = 0

        try:
            async for line in self._read_stream_until_cr(self.proc.stdout):
                if not line:
                    continue

                transferred_bytes, progress, speed = self._parse_rsync_line(line)

                if transferred_bytes is not None:
                    now = asyncio.get_running_loop().time()
                    if not self.is_paused and ((now - last_update > 1.0) or (progress == 100)):
                        # v10.18: Ajuster la progression en mode RESUME
                        # La progression rsync est relative aux fichiers restants à copier
                        # On doit la recalculer par rapport au total incluant ce qui est déjà copié
                        if self.bytes_already_copied > 0 and self.total_source_size > 0:
                            # Calculer les bytes restants à transférer
                            bytes_remaining = self.total_source_size - self.bytes_already_copied
                            # transferred_bytes est relatif aux fichiers restants
                            # Calculer la progression globale
                            total_done = self.bytes_already_copied + transferred_bytes
                            adjusted_progress = int((total_done / self.total_source_size) * 100)
                            adjusted_progress = min(100, max(0, adjusted_progress))

                            # ETA doit aussi être ajusté - on utilise les bytes restants
                            eta_str = self.eta_estimator.update(transferred_bytes, bytes_remaining)
                        else:
                            adjusted_progress = progress
                            eta_str = self.eta_estimator.update(transferred_bytes, self.total_source_size)

                        await self._report_status("RUNNING",
                                                  progress=adjusted_progress,
                                                  speed=speed,
                                                  eta=eta_str)
                        last_update = now

        except asyncio.TimeoutError:
            # v12.8.0: rsync bloqué - tuer le process group et signaler l'erreur
            logger.error(f"⚠️ rsync timeout après {RSYNC_INACTIVITY_TIMEOUT}s d'inactivité - kill process group {self.pgid}")
            try:
                os.killpg(self.pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError) as e:
                logger.debug(f"Erreur killpg: {e}")
            return (-1, f"rsync timeout: aucune donnée reçue depuis {RSYNC_INACTIVITY_TIMEOUT} secondes")

        return_code = await self.proc.wait()
        stderr_bytes = await self.proc.stderr.read()
        stderr = stderr_bytes.decode('utf-8', errors='replace')

        return return_code, stderr

    async def _report_status(self, s, error=None, **kwargs):
        loop = asyncio.get_running_loop()
        if "manual_command" not in kwargs: kwargs["manual_command"] = None
        if self.final_path_for_ui and "final_path" not in kwargs:
            kwargs["final_path"] = self.final_path_for_ui

        # v10.17.2: Tracker la progression pour l'envoyer en cas d'erreur
        if "progress" in kwargs and kwargs["progress"] is not None:
            self.last_known_progress = kwargs["progress"]

        # v10.17.2: Si on passe en FAILED, inclure la dernière progression connue
        # pour que le serveur ait la vraie valeur (pas celle du cache qui peut être fausse)
        if s == "FAILED" and "progress" not in kwargs:
            kwargs["progress"] = self.last_known_progress

        await loop.run_in_executor(None, lambda: update_job_status(self.job_id, s, error, **kwargs))

    async def eject_source_secured(self, silent=False):
        loop = asyncio.get_running_loop()
        logger.info(f"Tentative d'ejection : {self.source}")
        try:
            res = await loop.run_in_executor(None, lambda: subprocess.run(["diskutil", "eject", self.source],
                                                                          capture_output=True, text=True))
            if res.returncode == 0:
                logger.info("Ejection reussie.")
                if not silent: await self._report_status("EJECTED", error=None)
                self.stop_waiting_event.set()
                return True
            else:
                await self._report_status("FAILED_EJECT", error=res.stderr.strip())
                return False
        except Exception as e:
            await self._report_status("FAILED_EJECT", error=str(e))
            return False

    async def pause(self):
        if self.proc and not self.is_paused:
            try:
                # STAB-02: Verifier que pgid est valide avant d'envoyer le signal
                if self.pgid is not None:
                    os.killpg(self.pgid, signal.SIGSTOP)
                    self.is_paused = True
                    await self._report_status("PAUSED", speed="En Pause")
            except (ProcessLookupError, OSError) as e:
                # STAB-02: Le processus peut avoir termine entre temps
                logger.debug(f"Impossible de mettre en pause: {e}")

    async def resume(self):
        if self.proc and self.is_paused:
            try:
                # STAB-02: Verifier que pgid est valide avant d'envoyer le signal
                if self.pgid is not None:
                    os.killpg(self.pgid, signal.SIGCONT)
                    self.is_paused = False
                    await self._report_status("RUNNING")
            except (ProcessLookupError, OSError) as e:
                # STAB-02: Le processus peut avoir termine entre temps
                logger.debug(f"Impossible de reprendre: {e}")

    async def stop(self):
        if self.proc:
            # STAB-02: Verifier pgid avant chaque operation
            if self.pgid is None:
                logger.debug("stop() appelé mais pgid est None")
                return

            if self.is_paused:
                try:
                    os.killpg(self.pgid, signal.SIGCONT)
                except (ProcessLookupError, OSError) as e:
                    logger.debug(f"Erreur SIGCONT dans stop: {e}")
            try:
                os.killpg(self.pgid, signal.SIGTERM)
            except (ProcessLookupError, OSError) as e:
                logger.debug(f"Erreur SIGTERM dans stop: {e}")
            try:
                await asyncio.wait_for(self.proc.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                try:
                    os.killpg(self.pgid, signal.SIGKILL)
                except (ProcessLookupError, OSError) as e:
                    logger.debug(f"Erreur SIGKILL dans stop: {e}")

    # ============================================================
    # v10.18.2: Mode REVERIFY et REPAIR
    # ============================================================

    async def _handle_reverify_mode(self):
        """
        v10.18.2: Gère le mode REVERIFY pour re-vérifier un job CORRUPTED.

        1. Recalcule le manifest de la carte source
        2. Envoie ce manifest au serveur via /api/jobs/reverify/{job_id}
        3. Le serveur compare et retourne:
           - VERIFIED_OK si tout est OK (faux négatif corrigé)
           - REPAIR_NEEDED si des fichiers sont vraiment corrompus
        """
        await self._report_status("RUNNING",
                                  progress=0,
                                  speed="Re-vérification...",
                                  eta="Calcul manifest...",
                                  error_message="")

        # Calculer le manifest complet de la carte
        logger.info(f"🔄 [REVERIFY] Calcul du manifest de {self.source}...")
        mhl_path = self._generate_quick_manifest()
        if not mhl_path:
            logger.error("❌ [REVERIFY] Échec génération manifest")
            await self._report_status("FAILED", error="Échec génération manifest source")
            return

        # Charger le manifest
        try:
            with open(self.temp_mhl_path, 'r') as f:
                manifest_data = json.load(f)
        except Exception as e:
            logger.error(f"❌ [REVERIFY] Erreur lecture manifest: {e}")
            await self._report_status("FAILED", error=f"Erreur lecture manifest: {e}")
            return

        logger.info(f"🔄 [REVERIFY] Envoi de {len(manifest_data.get('files', []))} fichiers au serveur...")

        await self._report_status("RUNNING",
                                  progress=50,
                                  speed="Envoi au serveur...",
                                  eta="En attente...")

        # Envoyer au serveur pour re-vérification
        loop = asyncio.get_running_loop()
        success = await loop.run_in_executor(
            None, lambda: send_reverify_request(self.job_id, manifest_data)
        )

        if success:
            logger.info(f"✅ [REVERIFY] Manifest envoyé, serveur en cours de vérification...")
            # Le serveur fera passer le job en VERIFIED_OK ou REPAIR_NEEDED
            # On ne change pas le status ici, on laisse le serveur le faire
        else:
            logger.error(f"❌ [REVERIFY] Échec envoi manifest au serveur")
            await self._report_status("FAILED", error="Échec envoi manifest au serveur")

    async def _handle_repair_mode(self, corrupted_files: List[Dict]):
        """
        v11.1.2: Gère le mode REPAIR pour recopier les fichiers corrompus.

        OPTIMISATION: Utilise un SEUL rsync avec --files-from au lieu d'un
        rsync par fichier (gain de performance ~10x).

        1. Vérifie que tous les fichiers source existent
        2. Crée un fichier temporaire avec la liste des fichiers à réparer
        3. Lance UN SEUL rsync avec --files-from --relative
        4. Relance la vérification
        """
        await self._report_status("RUNNING",
                                  progress=0,
                                  speed="Réparation...",
                                  eta=f"{len(corrupted_files)} fichiers à recopier",
                                  error_message="")

        # Récupérer le chemin destination
        prev_path = self.job.get("final_path") or self.job.get("destination_path")
        if not prev_path:
            logger.error("❌ [REPAIR] Pas de chemin destination")
            await self._report_status("FAILED", error="Pas de chemin destination")
            return

        # Convertir le path UI en path local
        if prev_path.startswith("/nas/"):
            destination = self._ui_to_local_path(prev_path)
        else:
            destination = prev_path

        logger.info(f"🔧 [REPAIR] Réparation de {len(corrupted_files)} fichiers vers {destination}")

        # Étape 1: Vérifier que tous les fichiers source existent
        missing_files = []
        valid_files = []
        for cf in corrupted_files:
            rel_path = cf.get("path")
            if not rel_path:
                continue
            src_file = os.path.join(self.source, rel_path)
            if not os.path.exists(src_file):
                missing_files.append(rel_path)
            else:
                valid_files.append(rel_path)

        if missing_files:
            logger.warning(f"⚠️ [REPAIR] {len(missing_files)} fichiers source manquants: {missing_files[:5]}...")

        if not valid_files:
            logger.error("❌ [REPAIR] Aucun fichier source disponible pour réparation")
            await self._report_status("FAILED", error="Tous les fichiers source sont manquants")
            return

        # Étape 2: Créer fichier temporaire avec liste des fichiers à réparer
        repair_list_path = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='_repair.txt') as f:
                for rel_path in valid_files:
                    f.write(rel_path + '\n')
                repair_list_path = f.name

            logger.info(f"🔧 [REPAIR] Liste créée: {repair_list_path} ({len(valid_files)} fichiers)")

            # Étape 3: UN SEUL rsync avec --files-from
            await self._report_status("RUNNING",
                                      progress=10,
                                      speed=f"Copie de {len(valid_files)} fichiers...",
                                      eta="Calcul...")

            # Calculer la taille totale pour l'ETA
            total_repair_size = sum(
                cf.get("size", 0) for cf in corrupted_files
                if cf.get("path") in valid_files
            )
            self.total_source_size = total_repair_size if total_repair_size > 0 else 1
            self.eta_estimator = RobustEtaEstimator()  # Reset ETA

            cmd = [
                RSYNC_BIN, "-av", "--info=progress2", "--outbuf=L",
                "--files-from", repair_list_path,
                "--relative",   # Préserve la structure des répertoires
                "--inplace",    # Écrit directement (pas de .tmp)
                f"{self.source.rstrip('/')}/",
                destination
            ]

            logger.info(f"🔧 [REPAIR] Commande: {' '.join(cmd)}")

            # Exécuter rsync avec suivi de progression
            return_code, stderr = await self._execute_rsync(cmd)

            if return_code not in [0, 24]:  # 24 = some files vanished (acceptable)
                error_msg = stderr[:200] if stderr else f"Code retour {return_code}"
                logger.error(f"❌ [REPAIR] Échec rsync: {error_msg}")
                await self._report_status("FAILED",
                                          error=f"Réparation échouée: {error_msg}",
                                          progress=50)
                return

            repaired_count = len(valid_files)
            logger.info(f"✅ [REPAIR] {repaired_count} fichiers réparés")

        except Exception as e:
            logger.error(f"❌ [REPAIR] Erreur: {e}")
            await self._report_status("FAILED", error=f"Erreur réparation: {str(e)[:100]}")
            return

        finally:
            # Nettoyer fichier temporaire
            if repair_list_path and os.path.exists(repair_list_path):
                try:
                    os.remove(repair_list_path)
                except OSError:
                    pass

        # Étape 4: Relancer la vérification avec le manifest complet
        logger.info(f"✅ [REPAIR] {repaired_count} fichiers réparés, lancement vérification...")

        await self._report_status("RUNNING",
                                  progress=100,
                                  speed="Vérification finale...",
                                  eta="En cours...")

        # Recalculer le manifest et envoyer pour vérification finale
        mhl_path = self._generate_quick_manifest()
        if mhl_path:
            try:
                with open(self.temp_mhl_path, 'r') as f:
                    manifest_data = json.load(f)

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(
                    None, lambda: send_verification_request(self.job_id, manifest_data)
                )
                logger.info("✅ [REPAIR] Vérification finale lancée")
            except Exception as e:
                logger.error(f"❌ [REPAIR] Erreur vérification finale: {e}")
                await self._report_status("FAILED", error=f"Erreur vérification: {e}")