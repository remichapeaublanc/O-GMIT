"""
O-GMIT - Types d'événements inter-briques
==========================================
Définit les types d'événements échangés entre les briques.

Chaque brique peut publier et souscrire à ces événements.
La persistence est assurée par events.db (SQLite).
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from datetime import datetime
import json


class EventType(str, Enum):
    """Types d'événements inter-briques."""

    # B1 Backup → B2 Prep
    JOB_VERIFIED = "JOB_VERIFIED"           # Job B1 vérifié OK, prêt pour prep
    JOB_DELETED = "JOB_DELETED"             # Job B1 supprimé (cleanup B2)
    JOB_PATH_CHANGED = "JOB_PATH_CHANGED"   # Chemin du job modifié (renommage)

    # B2 Prep → B1 Backup
    PROXY_READY = "PROXY_READY"             # Proxies générés pour un job
    PROXY_FAILED = "PROXY_FAILED"           # Échec génération proxy
    SCAN_COMPLETE = "SCAN_COMPLETE"         # Scan terminé (fichiers indexés)

    # B2 Prep → B3 Notes (futur)
    TASK_READY_FOR_NOTES = "TASK_READY_FOR_NOTES"  # Tâche prête pour notes

    # B3 Notes → B4 Edit (futur)
    NOTES_COMPLETE = "NOTES_COMPLETE"       # Notes finalisées

    # Générique
    HEARTBEAT = "HEARTBEAT"                 # Health check inter-briques
    ERROR = "ERROR"                         # Erreur générique


class EventSource(str, Enum):
    """Sources des événements (briques)."""
    B0_HUB = "B0_HUB"
    B1_BACKUP = "B1_BACKUP"
    B2_PREP = "B2_PREP"
    B3_NOTES = "B3_NOTES"
    B4_EDIT = "B4_EDIT"


class EventStatus(str, Enum):
    """Statut de traitement d'un événement."""
    PENDING = "PENDING"           # Créé, en attente de delivery
    DELIVERED = "DELIVERED"       # Webhook envoyé avec succès
    PROCESSED = "PROCESSED"       # Traité par le destinataire
    FAILED = "FAILED"             # Échec définitif après retries


@dataclass
class Event:
    """
    Représente un événement inter-briques.

    Chaque événement est:
    - Persisté dans events.db
    - Ajouté à l'outbox pour delivery webhook
    - Idempotent via event_id unique
    """
    id: Optional[int] = None                # ID auto-généré
    event_id: str = ""                      # UUID unique pour idempotence
    event_type: EventType = EventType.HEARTBEAT
    source: EventSource = EventSource.B1_BACKUP
    target: Optional[EventSource] = None    # Destinataire (None = broadcast)
    payload: Dict[str, Any] = field(default_factory=dict)
    status: EventStatus = EventStatus.PENDING
    created_at: str = ""
    processed_at: Optional[str] = None
    processed_by: Optional[str] = None      # Brique qui a traité

    def to_dict(self) -> Dict[str, Any]:
        """Convertit en dictionnaire pour JSON."""
        return {
            "id": self.id,
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "source": self.source.value,
            "target": self.target.value if self.target else None,
            "payload": self.payload,
            "status": self.status.value,
            "created_at": self.created_at,
            "processed_at": self.processed_at,
            "processed_by": self.processed_by,
        }

    def payload_json(self) -> str:
        """Retourne le payload en JSON string."""
        return json.dumps(self.payload)

    @classmethod
    def from_row(cls, row: dict) -> "Event":
        """Crée un Event depuis une ligne SQLite."""
        payload = row.get("payload", "{}")
        if isinstance(payload, str):
            payload = json.loads(payload)

        return cls(
            id=row.get("id"),
            event_id=row.get("event_id", ""),
            event_type=EventType(row.get("event_type", "HEARTBEAT")),
            source=EventSource(row.get("source", "B1_BACKUP")),
            target=EventSource(row["target"]) if row.get("target") else None,
            payload=payload,
            status=EventStatus(row.get("status", "PENDING")),
            created_at=row.get("created_at", ""),
            processed_at=row.get("processed_at"),
            processed_by=row.get("processed_by"),
        )


@dataclass
class OutboxEntry:
    """
    Entrée dans l'outbox pour delivery webhook.

    Pattern Outbox: garantit qu'aucun événement n'est perdu
    même en cas de crash entre commit et envoi webhook.
    """
    id: Optional[int] = None
    event_id: str = ""
    target_url: str = ""
    status: str = "PENDING"             # PENDING, SENT, FAILED
    attempts: int = 0
    max_attempts: int = 3
    next_retry_at: Optional[str] = None
    last_error: Optional[str] = None
    created_at: str = ""
    sent_at: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "OutboxEntry":
        """Crée un OutboxEntry depuis une ligne SQLite."""
        return cls(
            id=row.get("id"),
            event_id=row.get("event_id", ""),
            target_url=row.get("target_url", ""),
            status=row.get("status", "PENDING"),
            attempts=row.get("attempts", 0),
            max_attempts=row.get("max_attempts", 3),
            next_retry_at=row.get("next_retry_at"),
            last_error=row.get("last_error"),
            created_at=row.get("created_at", ""),
            sent_at=row.get("sent_at"),
        )
