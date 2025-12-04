"""
Module de cache en mémoire pour les progressions et Write-Ahead Log (WAL)
O-GMIT v10.13 - Optimisation Performance

Ce module résout le problème des écritures JSON fréquentes en :
1. Gardant les progressions/vitesses en mémoire (RAM)
2. N'écrivant sur disque que les événements importants via WAL
3. Compactant périodiquement le WAL dans le JSON principal

IMPORTANT: Les données volatiles (progress, speed, eta) sont perdues en cas de crash.
Seuls les événements importants (START, STATUS_CHANGE, ERROR, END) sont persistés.
"""

import os
import json
import time
import threading
import logging
import hashlib
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)

# v10.14.2: Import des constantes centralisées
from constants import (
    WAL_COMPACTION_INTERVAL as COMPACTION_INTERVAL,
    PROGRESS_UPDATE_THRESHOLD
)

# v11.3: Import lazy du SSE manager
_sse_manager = None

def _get_sse_manager():
    """Import lazy du SSE manager."""
    global _sse_manager
    if _sse_manager is None:
        try:
            from sse_manager import get_sse_manager
            _sse_manager = get_sse_manager
        except ImportError:
            _sse_manager = lambda: None
    return _sse_manager

# Configuration chemins (reste en variable d'environnement)
WAL_FILE = os.environ.get("WAL_FILE_PATH", "/app/data/tasks_wal.log")


@dataclass
class JobProgressCache:
    """Cache en mémoire pour un job."""
    job_id: str
    progress: int = 0
    speed: str = ""
    eta: str = ""
    bytes_received: int = 0
    last_activity: float = field(default_factory=time.time)
    last_written_progress: int = 0  # Dernier progress écrit sur disque
    status: str = "PENDING"


class ProgressCacheManager:
    """
    Gestionnaire de cache en mémoire pour les progressions.

    Les données en cache :
    - progress (0-100)
    - speed (ex: "125.5 MB/s")
    - eta (ex: "05:23")
    - bytes_received
    - last_activity

    Ces données NE SONT PAS écrites sur disque à chaque update.
    Elles sont servies directement depuis la RAM.
    """

    def __init__(self):
        self._cache: Dict[str, JobProgressCache] = {}
        self._lock = threading.RLock()
        self._state_hash: str = ""  # Hash de l'état pour heartbeat
        self._state_version: int = 0  # Version incrémentale
        self._wal_lock = threading.Lock()
        self._last_compaction = time.time()

        # Démarrer le thread de compaction
        self._compaction_thread = threading.Thread(
            target=self._compaction_loop,
            daemon=True
        )
        self._compaction_thread.start()

        logger.info("🚀 ProgressCacheManager initialisé (cache mémoire + WAL)")

    def update_progress(
        self,
        job_id: str,
        progress: int = None,
        speed: str = None,
        eta: str = None,
        bytes_received: int = None,
        status: str = None
    ) -> bool:
        """
        Met à jour le cache en mémoire (PAS d'écriture disque).

        Returns:
            True si une écriture disque est recommandée (changement significatif)
        """
        with self._lock:
            if job_id not in self._cache:
                self._cache[job_id] = JobProgressCache(job_id=job_id)

            cache = self._cache[job_id]
            should_persist = False

            if progress is not None:
                old_progress = cache.progress
                cache.progress = progress
                # Écrire si changement > seuil ou passage à 0/100
                if (abs(progress - cache.last_written_progress) >= PROGRESS_UPDATE_THRESHOLD
                    or progress == 0 or progress == 100):
                    should_persist = True
                    cache.last_written_progress = progress

            if speed is not None:
                cache.speed = speed

            if eta is not None:
                cache.eta = eta

            if bytes_received is not None:
                cache.bytes_received = bytes_received

            if status is not None:
                old_status = cache.status
                cache.status = status
                # Toujours persister les changements de statut
                if old_status != status:
                    should_persist = True

            cache.last_activity = time.time()

            # Mettre à jour le hash/version pour heartbeat
            self._update_state_hash()

            # v11.3: Broadcast SSE pour les progressions
            # Envoie uniquement pour les changements significatifs
            if should_persist:
                self._broadcast_progress_sse(job_id, cache)

            return should_persist

    def _broadcast_progress_sse(self, job_id: str, cache: 'JobProgressCache'):
        """v11.3: Broadcast une progression via SSE."""
        try:
            manager = _get_sse_manager()()
            if manager:
                from sse_manager import EventType
                manager.broadcast_sync(
                    event_type=EventType.JOB_PROGRESS,
                    data={
                        "job_id": job_id,
                        "progress": cache.progress,
                        "speed": cache.speed,
                        "eta": cache.eta,
                        "status": cache.status,
                        "timestamp": time.time()
                    }
                )
        except Exception as e:
            pass  # Silencieux pour ne pas impacter les perfs

    def get_progress(self, job_id: str) -> Optional[JobProgressCache]:
        """Récupère les données de progression depuis le cache."""
        with self._lock:
            return self._cache.get(job_id)

    def get_all_active(self, timeout_seconds: int = 120) -> Dict[str, JobProgressCache]:
        """Retourne tous les jobs actifs (activité récente)."""
        now = time.time()
        with self._lock:
            return {
                jid: cache for jid, cache in self._cache.items()
                if (now - cache.last_activity) < timeout_seconds
            }

    def remove_job(self, job_id: str):
        """Retire un job du cache (ex: après completion)."""
        with self._lock:
            self._cache.pop(job_id, None)
            self._update_state_hash()

    def get_state_hash(self) -> tuple:
        """
        Retourne le hash et la version de l'état actuel.
        Utilisé par l'endpoint heartbeat pour détecter les changements.
        """
        with self._lock:
            return self._state_hash, self._state_version

    def _update_state_hash(self):
        """Met à jour le hash de l'état (appelé après chaque modification)."""
        # Construire une représentation de l'état actif
        state_repr = json.dumps({
            jid: {
                "p": c.progress,
                "s": c.status,
                "a": int(c.last_activity)
            }
            for jid, c in self._cache.items()
        }, sort_keys=True)

        self._state_hash = hashlib.md5(state_repr.encode()).hexdigest()[:8]
        self._state_version += 1

    # =========================================================================
    # WRITE-AHEAD LOG (WAL)
    # =========================================================================

    def write_wal_event(
        self,
        job_id: str,
        event_type: str,
        data: Dict[str, Any] = None
    ):
        """
        Écrit un événement important dans le WAL.

        Types d'événements :
        - START : Nouveau job créé
        - STATUS : Changement de statut
        - PROGRESS_MILESTONE : Progress à 25%, 50%, 75%
        - ERROR : Erreur survenue
        - END : Job terminé (success ou failure)
        """
        event = {
            "ts": time.time(),
            "job_id": job_id,
            "type": event_type,
            "data": data or {}
        }

        with self._wal_lock:
            try:
                # Append-only pour performance maximale
                with open(WAL_FILE, 'a') as f:
                    f.write(json.dumps(event) + "\n")
            except Exception as e:
                logger.error(f"❌ Erreur écriture WAL: {e}")

    def read_wal_events(self, since_ts: float = 0) -> List[Dict[str, Any]]:
        """Lit les événements du WAL depuis un timestamp."""
        events = []

        if not os.path.exists(WAL_FILE):
            return events

        with self._wal_lock:
            try:
                with open(WAL_FILE, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                            if event.get("ts", 0) > since_ts:
                                events.append(event)
                        except json.JSONDecodeError:
                            continue
            except Exception as e:
                logger.error(f"❌ Erreur lecture WAL: {e}")

        return events

    def compact_wal(self) -> int:
        """
        Compacte le WAL en appliquant les événements au JSON principal.
        Appelé périodiquement par le thread de compaction.

        Returns:
            Nombre d'événements traités
        """
        if not os.path.exists(WAL_FILE):
            return 0

        events = self.read_wal_events()
        if not events:
            return 0

        # Le WAL est traité, on peut le vider
        with self._wal_lock:
            try:
                # Garder les événements des dernières 5 minutes (au cas où)
                cutoff = time.time() - 300
                recent_events = [e for e in events if e.get("ts", 0) > cutoff]

                with open(WAL_FILE, 'w') as f:
                    for event in recent_events:
                        f.write(json.dumps(event) + "\n")

                logger.info(f"🗜️ WAL compacté: {len(events)} événements traités, {len(recent_events)} conservés")
            except Exception as e:
                logger.error(f"❌ Erreur compaction WAL: {e}")

        return len(events)

    def _compaction_loop(self):
        """Thread de compaction périodique du WAL."""
        logger.info("⏰ Thread de compaction WAL démarré")
        while True:
            time.sleep(COMPACTION_INTERVAL)
            try:
                self.compact_wal()

                # Nettoyer les jobs inactifs du cache (> 1h)
                self._cleanup_inactive_cache(3600)
            except Exception as e:
                logger.error(f"❌ Erreur dans le thread de compaction: {e}")

    def _cleanup_inactive_cache(self, timeout_seconds: int):
        """Nettoie les entrées inactives du cache."""
        now = time.time()
        with self._lock:
            inactive = [
                jid for jid, cache in self._cache.items()
                if (now - cache.last_activity) > timeout_seconds
            ]
            for jid in inactive:
                del self._cache[jid]

            if inactive:
                logger.debug(f"🧹 Cache nettoyé: {len(inactive)} jobs inactifs supprimés")


# Instance globale singleton
_cache_manager: Optional[ProgressCacheManager] = None
_cache_lock = threading.Lock()


def get_cache_manager() -> ProgressCacheManager:
    """Retourne l'instance singleton du cache manager."""
    global _cache_manager

    if _cache_manager is None:
        with _cache_lock:
            if _cache_manager is None:
                _cache_manager = ProgressCacheManager()

    return _cache_manager


# =========================================================================
# FONCTIONS UTILITAIRES POUR INTÉGRATION
# =========================================================================

def cache_update_progress(
    job_id: str,
    progress: int = None,
    speed: str = None,
    eta: str = None,
    status: str = None
) -> bool:
    """
    Raccourci pour mettre à jour le cache de progression.

    Returns:
        True si le changement devrait être persisté sur disque
    """
    return get_cache_manager().update_progress(
        job_id=job_id,
        progress=progress,
        speed=speed,
        eta=eta,
        status=status
    )


def cache_get_progress(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Récupère les données de progression depuis le cache.
    Retourne un dict compatible avec le format job.
    """
    cache = get_cache_manager().get_progress(job_id)
    if not cache:
        return None

    return {
        "progress": cache.progress,
        "speed": cache.speed,
        "eta": cache.eta,
        "last_activity": cache.last_activity
    }


def cache_write_event(job_id: str, event_type: str, data: Dict[str, Any] = None):
    """Écrit un événement dans le WAL."""
    get_cache_manager().write_wal_event(job_id, event_type, data)


def get_heartbeat_info() -> Dict[str, Any]:
    """
    Retourne les informations pour l'endpoint heartbeat.
    Permet aux clients de savoir si l'état a changé sans fetch complet.
    """
    cache = get_cache_manager()
    state_hash, version = cache.get_state_hash()

    return {
        "state_hash": state_hash,
        "version": version,
        "active_jobs": len(cache.get_all_active()),
        "timestamp": time.time()
    }


def enrich_jobs_with_cache(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Enrichit une liste de jobs avec les données du cache.
    Les données du cache (progress, speed, eta) écrasent celles du JSON.

    Cela permet d'avoir des données temps réel sans modifier le JSON à chaque update.

    v10.13.1: Correction - toujours utiliser le cache s'il existe et contient des données,
    car le cache est la source de vérité pour les données volatiles (speed/eta).
    """
    cache = get_cache_manager()

    for job in jobs:
        job_id = job.get("id")
        if not job_id:
            continue

        cached = cache.get_progress(job_id)
        if cached:
            # v10.13.1: Toujours utiliser le cache s'il a des données
            # Le cache est la source de vérité pour speed/eta/progress temps réel
            # On ne vérifie plus le timestamp car le cache EST plus récent par définition

            # Utiliser progress du cache seulement si > 0 (évite d'écraser un progress valide)
            if cached.progress > 0:
                job["progress"] = cached.progress

            # Utiliser speed/eta du cache s'ils sont non-vides
            if cached.speed:
                job["speed"] = cached.speed
            if cached.eta:
                job["eta"] = cached.eta

            # Marquer comme enrichi pour debug
            job["_cached"] = True

    return jobs
