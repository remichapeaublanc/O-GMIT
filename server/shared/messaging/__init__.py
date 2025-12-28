"""
O-GMIT - Messaging Module
=========================
Communication inter-briques via Event Bus SQLite.

Ce module fournit:
- EventBus: Bus d'événements persisté dans SQLite
- OutboxRelay: Envoi fiable des webhooks
- CircuitBreaker: Résilience aux pannes

Architecture:
    ┌──────────┐      events.db       ┌──────────┐
    │   B1     │ ──────────────────── │   B2     │
    │ Backup   │     EventBus         │  Prep    │
    └──────────┘                      └──────────┘
         │                                  │
         │ publish()                        │ publish()
         ▼                                  ▼
    ┌──────────┐                      ┌──────────┐
    │  Outbox  │ ──── webhooks ────── │  Outbox  │
    │  Relay   │   (circuit breaker)  │  Relay   │
    └──────────┘                      └──────────┘

Usage B1 (producteur):
    from shared.messaging import get_event_bus, EventType, EventSource

    bus = get_event_bus()
    bus.publish(
        event_type=EventType.JOB_VERIFIED,
        source=EventSource.B1_BACKUP,
        target=EventSource.B2_PREP,
        payload={"job_id": "abc123", "path": "/..."},
        target_url="http://ogmit-prep-api:9002/api/webhook/events"
    )

Usage B2 (consommateur webhook):
    @app.post("/api/webhook/events")
    async def receive_event(request: Request):
        bus = get_event_bus()
        event_id = request.headers.get("X-Event-ID")

        # Idempotence check
        if bus.is_already_processed(event_id):
            return {"status": "already_processed"}

        # Process event
        data = await request.json()
        process_event(data)

        # Mark as processed
        bus.record_processed(event_id, "B2_PREP")
        return {"status": "ok"}
"""

# Types d'événements
from .event_types import (
    EventType,
    EventSource,
    EventStatus,
    Event,
    OutboxEntry,
)

# Event Bus
from .event_bus import (
    EventBus,
    get_event_bus,
)

# Circuit Breaker
from .circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    get_circuit_breaker,
    get_all_circuit_breakers,
)

# Outbox Relay
from .outbox_relay import (
    OutboxRelay,
    get_outbox_relay,
    start_outbox_relay,
    stop_outbox_relay,
)

__all__ = [
    # Types
    "EventType",
    "EventSource",
    "EventStatus",
    "Event",
    "OutboxEntry",
    # Bus
    "EventBus",
    "get_event_bus",
    # Circuit Breaker
    "CircuitBreaker",
    "CircuitState",
    "get_circuit_breaker",
    "get_all_circuit_breakers",
    # Relay
    "OutboxRelay",
    "get_outbox_relay",
    "start_outbox_relay",
    "stop_outbox_relay",
]

__version__ = "1.0.0"
