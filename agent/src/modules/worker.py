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

from api_client import update_job_status, send_verification_request, check_duplicate_request, get_state_from_api

logger = logging.getLogger(__name__)

NAS_LOCAL_MOUNT = os.environ.get("NAS_LOCAL_MOUNT", "/Volumes/O-GMIT_Data")
RSYNC_BIN = shutil.which("rsync") or "/usr/bin/rsync"

# --- CONSTANTES ---
IGNORED_DIRS = {".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information", "$RECYCLE.BIN"}
IGNORED_FILES = {".DS_Store"}
SAMPLE_SIZE = 1024 * 1024  # 1 MB
HASH_THRESHOLD_SIZE = 50 * 1024 * 1024

# --- ALGORITHME ETA (v9.6) ---
SMOOTHING_ALPHA = 0.05
MIN_SAMPLE_INTERVAL = 0.5
WARMUP_SAMPLES = 10
PESSIMISM_BASE = 0.5
PESSIMISM_START = 1.0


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

        sigma = math.sqrt(self.var_speed) if self.var_speed > 0 else 0
        dynamic_k = PESSIMISM_BASE + (PESSIMISM_START * ((1.0 - progress) ** 2))
        pessimistic_speed = self.avg_speed - (dynamic_k * sigma)

        if progress < 0.2:
            ramp_factor = 0.4 + (progress * 3.0)
            pessimistic_speed *= ramp_factor

        pessimistic_speed = max(pessimistic_speed, 10_000)

        remaining_bytes = total_bytes - current_bytes
        if remaining_bytes < 0: remaining_bytes = 0

        raw_eta = remaining_bytes / pessimistic_speed

        if self.display_eta_seconds is None:
            self.display_eta_seconds = raw_eta
        else:
            self.display_eta_seconds = (self.display_eta_seconds * 0.95) + (raw_eta * 0.05)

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

        server_path_raw = job["destination_path"]
        if server_path_raw.startswith("/nas"):
            self.rel_root_path = server_path_raw[4:].lstrip("/")
        else:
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
        if local_path.startswith(NAS_LOCAL_MOUNT):
            rel = os.path.relpath(local_path, NAS_LOCAL_MOUNT)
            return f"/nas/{rel}"
        return local_path

    def _ui_to_local_path(self, ui_path):
        # SEC-01: Protection contre path traversal
        if ui_path.startswith("/nas"):
            rel = ui_path[5:]
            # Normaliser et vérifier que le chemin ne sort pas du NAS
            full_path = os.path.normpath(os.path.join(NAS_LOCAL_MOUNT, rel))
            if not full_path.startswith(os.path.normpath(NAS_LOCAL_MOUNT)):
                logger.error(f"⚠️ Path traversal détecté: {ui_path}")
                raise ValueError(f"Path traversal attempt detected: {ui_path}")
            return full_path
        return ui_path

    def _compute_card_signature(self) -> str:
        logger.info("Calcul de la signature et Taille Totale...")
        total_size = 0
        first_file_hash = "nohash"
        try:
            for root, dirs, files in os.walk(self.source):
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
                for f in files:
                    if f.startswith("."): continue
                    fp = os.path.join(root, f)
                    try:
                        s = os.path.getsize(fp)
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
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
                for file_name in files:
                    if file_name in IGNORED_FILES or file_name.startswith("._") or file_name.endswith(
                        ".mhl.json"): continue
                    full_path = os.path.join(root, file_name)
                    relative_path = os.path.relpath(full_path, self.source)
                    try:
                        stats = os.stat(full_path)
                        f_size = stats.st_size

                        if f_size > HASH_THRESHOLD_SIZE:
                            hasher = xxhash.xxh64()
                            with open(full_path, 'rb') as f:
                                hasher.update(f.read(SAMPLE_SIZE))
                                if f_size > SAMPLE_SIZE:
                                    f.seek(max(0, f_size - SAMPLE_SIZE))
                                    hasher.update(f.read(SAMPLE_SIZE))
                            q_hash = hasher.hexdigest()
                            method = "quick_v1"
                        else:
                            q_hash = "skipped_small_file"
                            method = "size_mtime_only"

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
            speed = match_spd.group(0) if match_spd else "N/A"

            return current_bytes, percent, speed
        except Exception:
            return None, None, None

    async def _read_stream_until_cr(self, stream):
        buffer = bytearray()
        while True:
            try:
                chunk = await stream.read(1)
                if not chunk:
                    if buffer: yield buffer.decode('utf-8', errors='replace')
                    break
                if chunk == b'\r' or chunk == b'\n':
                    if buffer:
                        yield buffer.decode('utf-8', errors='replace').strip()
                        buffer.clear()
                else:
                    buffer.extend(chunk)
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

    async def run(self):
        logger.info(f"Job {self.job_id} : Démarrage Analyse...")

        self.card_signature = self._compute_card_signature()

        await self._report_status("RUNNING",
                                  progress=0,
                                  speed="Analyse...",
                                  eta="Calcul...",
                                  signature=self.card_signature)

        check_result = await asyncio.get_running_loop().run_in_executor(
            None, lambda: check_duplicate_request(self.job_id, self.source, self.card_signature)
        )

        mode = "STANDARD"

        if check_result.get("status") == "DUPLICATE_FOUND":
            prev_job = check_result.get("previous_job", {})
            logger.warning(f"⚠️ Doublon détecté avec Job {prev_job.get('id')}")

            await self._report_status("DUPLICATE_DETECTED",
                                      error_message=f"Doublon potentiel ({prev_job.get('status')})",
                                      progress=0)

            decision = None
            while not decision:
                if self.stop_waiting_event.is_set(): return
                state = await asyncio.get_running_loop().run_in_executor(None, get_state_from_api)
                if state:
                    for j in state.get("jobs", []):
                        if j["id"] == self.job_id:
                            if j["status"] == "RESUME":
                                # --- CORRECTIF CRITIQUE v9.7 : Validation de Reprise ---
                                # On vérifie si le job précédent avait un chemin valide.
                                # Si annulé trop tôt, final_path est vide.
                                prev_path_ui = prev_job.get("final_path")

                                if prev_path_ui and prev_path_ui.startswith("/nas/"):
                                    decision = "RESUME"
                                    self.destination = self._ui_to_local_path(prev_path_ui)
                                    self.final_path_for_ui = prev_path_ui
                                    logger.info(f"🛠️ Mode REPRISE activé. Cible : {self.destination}")
                                else:
                                    # Si chemin invalide (Annulé), on bascule en Force New
                                    logger.warning(
                                        "⚠️ Reprise impossible (Chemin invalide/Annulé). Bascule en NOUVEAU.")
                                    decision = "FORCE_NEW"

                            elif j["status"] == "FORCE_NEW":
                                decision = "FORCE_NEW"
                                logger.info("🆕 Mode NOUVELLE COPIE forcé.")
                            elif j["status"] == "CANCELLING":
                                return

                if not decision:
                    await asyncio.sleep(2)

            mode = decision

        if mode != "RESUME":
            self.destination = self._calculate_next_free_path()
            self.final_path_for_ui = self._local_to_ui_path(self.destination)
            logger.info(f"📂 Nouvelle destination calculée : {self.destination}")

        await self._report_status("RUNNING", final_path=self.final_path_for_ui)

        rsync_flags = ["-av", "--info=progress2", "--outbuf=L", "--no-inc-recursive", "--exclude", "*.mhl.json"]
        for d in IGNORED_DIRS: rsync_flags.extend(["--exclude", d])
        for f in IGNORED_FILES: rsync_flags.extend(["--exclude", f])

        if mode == "RESUME":
            rsync_flags.extend(["--inplace", "--no-whole-file", "--size-only", "-i"])

        cmd = [RSYNC_BIN] + rsync_flags + [f"{self.source.rstrip('/')}/", self.destination]

        mhl_temp_path = self._generate_quick_manifest()
        if not mhl_temp_path:
            await self._report_status("FAILED", error="Erreur Manifeste.")
            return

        try:
            os.makedirs(self.destination, exist_ok=True)
        except PermissionError:
            # Message clair pour l'utilisateur novice
            await self._report_status("FAILED", error=f"❌ Destination inaccessible: {self.destination}. Vérifiez que le dossier NAS est monté en SMB sur ce Mac.")
            return
        except FileNotFoundError:
            await self._report_status("FAILED", error=f"❌ Chemin destination introuvable: {self.destination}. Le volume NAS n'est peut-être pas monté.")
            return
        except OSError as e:
            await self._report_status("FAILED", error=f"❌ Erreur accès destination: {e}. Vérifiez le montage SMB du NAS.")
            return

        try:
            self.proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, start_new_session=True
            )
            self.pgid = os.getpgid(self.proc.pid)
            last_update = 0

            async for line in self._read_stream_until_cr(self.proc.stdout):
                if not line: continue

                transferred_bytes, progress, speed = self._parse_rsync_line(line)

                if transferred_bytes is not None:
                    now = asyncio.get_running_loop().time()
                    if not self.is_paused and ((now - last_update > 1.0) or (progress == 100)):
                        eta_str = self.eta_estimator.update(transferred_bytes, self.total_source_size)

                        await self._report_status("RUNNING",
                                                  progress=progress,
                                                  speed=speed,
                                                  eta=eta_str)
                        last_update = now

            return_code = await self.proc.wait()

            if return_code == 0 or return_code == 24:
                logger.info("Copie terminee.")
                await self._report_status("TRANSFER_COMPLETE", progress=100, verification_progress=0,
                                          final_path=self.final_path_for_ui, eta="")

                if self.temp_mhl_path and os.path.exists(self.temp_mhl_path):
                    try:
                        with open(self.temp_mhl_path, 'r') as f:
                            mhl_data = json.load(f)

                        # AGT-M02: Validation du JSON manifeste avant envoi
                        if not isinstance(mhl_data, dict):
                            raise ValueError("MHL data doit etre un dictionnaire")
                        if "files" not in mhl_data:
                            raise ValueError("MHL data doit contenir une cle 'files'")
                        if not isinstance(mhl_data["files"], list):
                            raise ValueError("MHL files doit etre une liste")

                        await asyncio.get_running_loop().run_in_executor(None,
                                                                         lambda: send_verification_request(self.job_id,
                                                                                                           mhl_data))
                    except json.JSONDecodeError as e:
                        logger.error(f"AGT-M02: MHL JSON invalide: {e}")
                    except ValueError as e:
                        logger.error(f"AGT-M02: MHL structure invalide: {e}")
                    except Exception as e:
                        logger.error(f"Erreur envoi MHL: {e}")
                    try:
                        os.remove(self.temp_mhl_path)
                    except OSError as e:
                        # STAB-02: Log si on ne peut pas supprimer le fichier temp
                        logger.debug(f"Impossible de supprimer le MHL temporaire: {e}")

                logger.info("Attente ordre final...")
                while not self.stop_waiting_event.is_set():
                    try:
                        await asyncio.wait_for(self.stop_waiting_event.wait(), timeout=5.0)
                    except asyncio.TimeoutError:
                        pass

            elif return_code in [20, -15, -2, -9]:
                await self._report_status("FAILED", error="Arrêt utilisateur.")
            else:
                err_bytes = await self.proc.stderr.read()
                err_msg = err_bytes.decode()
                clean_err = f"Rsync Code {return_code}"
                if return_code == 23:
                    clean_err = "Erreur 23: I/O (Disque ?)"
                elif return_code == 12:
                    clean_err = "Erreur 12: Espace/Réseau"
                elif "Device not configured" in err_msg:
                    clean_err = "Erreur Critique: Carte éjectée !"
                await self._report_status("FAILED", error=clean_err)

        except asyncio.CancelledError:
            await self.stop()
        except Exception as e:
            logger.error(f"Crash: {e}")
            await self._report_status("FAILED", error=str(e))
        finally:
            # AGT-M05: Nettoyage des ressources temporaires dans tous les cas
            self._cleanup_temp_resources()

    async def _report_status(self, s, error=None, **kwargs):
        loop = asyncio.get_running_loop()
        if "manual_command" not in kwargs: kwargs["manual_command"] = None
        if self.final_path_for_ui and "final_path" not in kwargs:
            kwargs["final_path"] = self.final_path_for_ui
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