"""
O-GMIT - Event Bus SQLite
=========================
Bus d'événements persisté dans SQLite pour communication inter-briques.

Features:
- Persistence ACID (transactions SQLite)
- Pattern Outbox (aucun événement perdu)
- Idempotence (event_id unique)
- Multi-reader (WAL mode)

Usage:
    from shared.messaging import EventBus, EventType, EventSource

    # Initialiser (une fois au démarrage)
    bus = EventBus("/shared/data")

    # Publier un événement
    event_id = bus.publish(
        event_type=EventType.JOB_VERIFIED,
        source=EventSource.B1_BACKUP,
        target=EventSource.B2_PREP,
        payload={"job_id": "abc123", "path": "/volume1/..."},
        target_url="http://ogmit-prep-api:9002/api/webhook/events"
    )

    # Consommer les événements non traités
    events = bus.get_unprocessed(target=EventSource.B2_PREP)
    for event in events:
        process(event)
        bus.mark_processed(event.event_id, processed_by="B2_PREP")
"""

import sqlite3
import logging
import uuid
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from contextlib import contextmanager
import threading

from .event_types import (
    Event, EventType, EventSource, EventStatus, OutboxEntry
)

logger = logging.getLogger(__name__)

# Lock global pour éviter les conflits d'écriture SQLite
_db_lock = threading.Lock()


class EventBus:
    """
    Bus d'événements SQLite pour communication inter-briques.

    Utilise le pattern Outbox pour garantir qu'aucun événement
    n'est perdu, même en cas de crash.
    """

    SCHEMA = """
    -- Table des événements (source de vérité)
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT UNIQUE NOT NULL,
        event_type TEXT NOT NULL,
        source TEXT NOT NULL,
        target TEXT,
        payload TEXT DEFAULT '{}',
        status TEXT DEFAULT 'PENDING',
        created_at TEXT NOT NULL,
        processed_at TEXT,
        processed_by TEXT
    );

    -- Index pour requêtes fréquentes
    CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
    CREATE INDEX IF NOT EXISTS idx_events_target ON events(target);
    CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
    CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at);

    -- Table Outbox pour delivery fiable
    CREATE TABLE IF NOT EXISTS outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL,
        target_url TEXT NOT NULL,
        status TEXT DEFAULT 'PENDING',
        attempts INTEGER DEFAULT 0,
        max_attempts INTEGER DEFAULT 3,
        next_retry_at TEXT,
        last_error TEXT,
        created_at TEXT NOT NULL,
        sent_at TEXT,
        FOREIGN KEY (event_id) REFERENCES events(event_id)
    );

    -- Index pour le relay
    CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox(status);
    CREATE INDEX IF NOT EXISTS idx_outbox_retry ON outbox(next_retry_at);

    -- Table pour tracking idempotence (côté consommateur)
    CREATE TABLE IF NOT EXISTS processed_events (
        event_id TEXT PRIMARY KEY,
        processed_by TEXT NOT NULL,
        processed_at TEXT NOT NULL
    );
    """

    def __init__(self, data_dir: str = "/app/mnt_shared/data"):
        """
        Initialise le bus d'événements.

        Args:
            data_dir: Répertoire contenant events.db
        """
        self.data_dir = Path(data_dir)
        self.db_path = self.data_dir / "events.db"
        self._local = threading.local()

        # Créer le répertoire si nécessaire
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Initialiser le schéma
        self._init_schema()
        logger.info(f"EventBus initialisé: {self.db_path}")

    def _get_conn(self) -> sqlite3.Connection:
        """Retourne une connexion thread-local."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                str(self.db_path),
                timeout=30.0,
                check_same_thread=False
            )
            self._local.conn.row_factory = sqlite3.Row
            # WAL mode pour lecture concurrente
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=30000")
        return self._local.conn

    def _init_schema(self):
        """Initialise le schéma de la base."""
        with _db_lock:
            conn = self._get_conn()
            conn.executescript(self.SCHEMA)
            conn.commit()

    @contextmanager
    def _transaction(self):
        """Context manager pour transaction atomique."""
        conn = self._get_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def publish(
        self,
        event_type: EventType,
        source: EventSource,
        payload: Dict[str, Any],
        target: Optional[EventSource] = None,
        target_url: Optional[str] = None,
    ) -> str:
        """
        Publie un événement.

        Transaction atomique: event + outbox entry.
        Garantit qu'aucun événement n'est perdu.

        Args:
            event_type: Type d'événement
            source: Brique source
            payload: Données de l'événement
            target: Brique cible (optionnel)
            target_url: URL webhook pour delivery (optionnel)

        Returns:
            event_id unique
        """
        event_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()

        with _db_lock:
            with self._transaction() as conn:
                # 1. Insérer l'événement
                conn.execute(
                    """
                    INSERT INTO events
                        (event_id, event_type, source, target, payload, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        event_type.value,
                        source.value,
                        target.value if target else None,
                        json.dumps(payload),
                        EventStatus.PENDING.value,
                        now,
                    )
                )

                # 2. Ajouter à l'outbox si target_url fourni
                if target_url:
                    conn.execute(
                        """
                        INSERT INTO outbox
                            (event_id, target_url, status, attempts, created_at, next_retry_at)
                        VALUES (?, ?, 'PENDING', 0, ?, ?)
                        """,
                        (event_id, target_url, now, now)
                    )

        logger.info(
            f"Event published: {event_type.value} from {source.value} "
            f"-> {target.value if target else 'broadcast'} (id={event_id[:8]}...)"
        )
        return event_id

    def get_event(self, event_id: str) -> Optional[Event]:
        """Récupère un événement par son ID."""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM events WHERE event_id = ?",
            (event_id,)
        ).fetchone()
        return Event.from_row(dict(row)) if row else None

    def get_unprocessed(
        self,
        target: Optional[EventSource] = None,
        event_types: Optional[List[EventType]] = None,
        limit: int = 100,
    ) -> List[Event]:
        """
        Récupère les événements non traités.

        Args:
            target: Filtrer par destinataire
            event_types: Filtrer par types
            limit: Nombre max d'événements

        Returns:
            Liste d'événements à traiter
        """
        conn = self._get_conn()

        query = "SELECT * FROM events WHERE status = ?"
        params: List[Any] = [EventStatus.PENDING.value]

        if target:
            query += " AND (target = ? OR target IS NULL)"
            params.append(target.value)

        if event_types:
            placeholders = ",".join("?" * len(event_types))
            query += f" AND event_type IN ({placeholders})"
            params.extend(et.value for et in event_types)

        query += " ORDER BY created_at ASC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [Event.from_row(dict(row)) for row in rows]

    def mark_processed(
        self,
        event_id: str,
        processed_by: str,
    ) -> bool:
        """
        Marque un événement comme traité.

        Args:
            event_id: ID de l'événement
            processed_by: Nom de la brique qui a traité

        Returns:
            True si mis à jour
        """
        now = datetime.utcnow().isoformat()

        with _db_lock:
            conn = self._get_conn()
            result = conn.execute(
                """
                UPDATE events SET
                    status = ?,
                    processed_at = ?,
                    processed_by = ?
                WHERE event_id = ? AND status = ?
                """,
                (
                    EventStatus.PROCESSED.value,
                    now,
                    processed_by,
                    event_id,
                    EventStatus.PENDING.value,
                )
            )
            conn.commit()

        if result.rowcount > 0:
            logger.debug(f"Event {event_id[:8]}... marked processed by {processed_by}")
            return True
        return False

    def mark_delivered(self, event_id: str) -> bool:
        """Marque un événement comme délivré (webhook envoyé)."""
        with _db_lock:
            conn = self._get_conn()
            result = conn.execute(
                "UPDATE events SET status = ? WHERE event_id = ?",
                (EventStatus.DELIVERED.value, event_id)
            )
            conn.commit()
        return result.rowcount > 0

    def is_already_processed(self, event_id: str) -> bool:
        """
        Vérifie si un événement a déjà été traité (idempotence).

        Utilisé côté consommateur pour éviter les doublons.
        """
        conn = self._get_conn()
        row = conn.execute(
            "SELECT 1 FROM processed_events WHERE event_id = ?",
            (event_id,)
        ).fetchone()
        return row is not None

    def record_processed(self, event_id: str, processed_by: str) -> bool:
        """
        Enregistre qu'un événement a été traité (côté consommateur).

        Pour idempotence: si le même event_id arrive deux fois,
        le second appel sera ignoré.
        """
        now = datetime.utcnow().isoformat()
        try:
            with _db_lock:
                conn = self._get_conn()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO processed_events
                        (event_id, processed_by, processed_at)
                    VALUES (?, ?, ?)
                    """,
                    (event_id, processed_by, now)
                )
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"Erreur record_processed: {e}")
            return False

    # =========================================================================
    # OUTBOX MANAGEMENT
    # =========================================================================

    def get_pending_outbox(self, limit: int = 50) -> List[OutboxEntry]:
        """
        Récupère les entrées outbox à envoyer.

        Retourne les entrées:
        - En statut PENDING
        - Dont next_retry_at <= maintenant
        - Avec attempts < max_attempts
        """
        conn = self._get_conn()
        now = datetime.utcnow().isoformat()

        rows = conn.execute(
            """
            SELECT * FROM outbox
            WHERE status = 'PENDING'
              AND (next_retry_at IS NULL OR next_retry_at <= ?)
              AND attempts < max_attempts
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (now, limit)
        ).fetchall()

        return [OutboxEntry.from_row(dict(row)) for row in rows]

    def mark_outbox_sent(self, outbox_id: int) -> bool:
        """Marque une entrée outbox comme envoyée."""
        now = datetime.utcnow().isoformat()
        with _db_lock:
            conn = self._get_conn()
            result = conn.execute(
                """
                UPDATE outbox SET
                    status = 'SENT',
                    sent_at = ?
                WHERE id = ?
                """,
                (now, outbox_id)
            )
            conn.commit()
        return result.rowcount > 0

    def mark_outbox_failed(
        self,
        outbox_id: int,
        error: str,
        retry_delay_seconds: int = 30,
    ) -> bool:
        """
        Marque une entrée outbox comme échouée.

        Incrémente attempts et calcule next_retry_at.
        Si max_attempts atteint, passe en FAILED définitif.
        """
        now = datetime.utcnow()
        next_retry = (now + timedelta(seconds=retry_delay_seconds)).isoformat()

        with _db_lock:
            conn = self._get_conn()

            # Récupérer l'état actuel
            row = conn.execute(
                "SELECT attempts, max_attempts FROM outbox WHERE id = ?",
                (outbox_id,)
            ).fetchone()

            if not row:
                return False

            attempts = row["attempts"] + 1
            max_attempts = row["max_attempts"]

            if attempts >= max_attempts:
                # Échec définitif
                conn.execute(
                    """
                    UPDATE outbox SET
                        status = 'FAILED',
                        attempts = ?,
                        last_error = ?
                    WHERE id = ?
                    """,
                    (attempts, error, outbox_id)
                )
                logger.warning(f"Outbox {outbox_id} failed definitively: {error}")
            else:
                # Retry planifié
                conn.execute(
                    """
                    UPDATE outbox SET
                        attempts = ?,
                        next_retry_at = ?,
                        last_error = ?
                    WHERE id = ?
                    """,
                    (attempts, next_retry, error, outbox_id)
                )
                logger.info(f"Outbox {outbox_id} retry scheduled: attempt {attempts}")

            conn.commit()
        return True

    # =========================================================================
    # CLEANUP
    # =========================================================================

    def cleanup_old_events(self, days: int = 7) -> int:
        """
        Supprime les événements traités plus vieux que N jours.

        Args:
            days: Âge max en jours

        Returns:
            Nombre d'événements supprimés
        """
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()

        with _db_lock:
            conn = self._get_conn()

            # Supprimer les outbox liés
            conn.execute(
                """
                DELETE FROM outbox WHERE event_id IN (
                    SELECT event_id FROM events
                    WHERE status = 'PROCESSED' AND created_at < ?
                )
                """,
                (cutoff,)
            )

            # Supprimer les events
            result = conn.execute(
                """
                DELETE FROM events
                WHERE status = 'PROCESSED' AND created_at < ?
                """,
                (cutoff,)
            )
            conn.commit()

        deleted = result.rowcount
        if deleted > 0:
            logger.info(f"Cleanup: {deleted} old events deleted")
        return deleted

    def get_stats(self) -> Dict[str, Any]:
        """Retourne des statistiques sur le bus."""
        conn = self._get_conn()

        event_counts = conn.execute(
            """
            SELECT status, COUNT(*) as count
            FROM events
            GROUP BY status
            """
        ).fetchall()

        outbox_counts = conn.execute(
            """
            SELECT status, COUNT(*) as count
            FROM outbox
            GROUP BY status
            """
        ).fetchall()

        return {
            "events": {row["status"]: row["count"] for row in event_counts},
            "outbox": {row["status"]: row["count"] for row in outbox_counts},
        }


# Singleton global
_event_bus: Optional[EventBus] = None


def get_event_bus(data_dir: Optional[str] = None) -> EventBus:
    """
    Retourne l'instance singleton de l'EventBus.

    Args:
        data_dir: Chemin vers le répertoire data (utilisé au premier appel)

    Returns:
        Instance EventBus
    """
    global _event_bus
    if _event_bus is None:
        if data_dir is None:
            # Chemin par défaut selon environnement
            data_dir = os.environ.get(
                "OGMIT_SHARED_DATA",
                "/app/mnt_shared/data"
            )
        _event_bus = EventBus(data_dir)
    return _event_bus
