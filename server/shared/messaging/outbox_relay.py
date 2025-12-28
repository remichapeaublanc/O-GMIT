"""
O-GMIT - Outbox Relay
=====================
Background thread qui envoie les webhooks depuis l'outbox.

Features:
- Polling régulier (500ms par défaut)
- Retry avec backoff exponentiel
- Circuit breaker par destination
- Non-bloquant (thread séparé)

Usage:
    from shared.messaging import OutboxRelay, get_event_bus

    # Démarrer le relay au startup de l'app
    relay = OutboxRelay(get_event_bus())
    relay.start()

    # À l'arrêt
    relay.stop()
"""

import logging
import threading
import time
import httpx
from typing import Optional, Dict, Any
from datetime import datetime

from .event_bus import EventBus, get_event_bus
from .event_types import OutboxEntry
from .circuit_breaker import get_circuit_breaker

logger = logging.getLogger(__name__)


class OutboxRelay:
    """
    Relay pour envoi fiable des webhooks.

    Tourne en background et envoie les entrées de l'outbox
    vers leurs destinations respectives.
    """

    def __init__(
        self,
        event_bus: Optional[EventBus] = None,
        poll_interval: float = 0.5,
        http_timeout: float = 10.0,
        max_batch_size: int = 20,
        retry_base_delay: int = 5,
    ):
        """
        Initialise le relay.

        Args:
            event_bus: Instance EventBus (ou utilise singleton)
            poll_interval: Intervalle de polling en secondes
            http_timeout: Timeout des appels HTTP
            max_batch_size: Nombre max d'entrées par cycle
            retry_base_delay: Délai de base pour retry (secondes)
        """
        self.event_bus = event_bus or get_event_bus()
        self.poll_interval = poll_interval
        self.http_timeout = http_timeout
        self.max_batch_size = max_batch_size
        self.retry_base_delay = retry_base_delay

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False

        # Stats
        self.stats = {
            "sent": 0,
            "failed": 0,
            "retried": 0,
            "circuit_open_skips": 0,
        }

    def start(self):
        """Démarre le relay en background."""
        if self._running:
            logger.warning("OutboxRelay already running")
            return

        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(
            target=self._run_loop,
            name="OutboxRelay",
            daemon=True,
        )
        self._thread.start()
        logger.info("OutboxRelay started")

    def stop(self, timeout: float = 5.0):
        """
        Arrête le relay proprement.

        Args:
            timeout: Temps max d'attente pour arrêt
        """
        if not self._running:
            return

        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        self._running = False
        logger.info("OutboxRelay stopped")

    def _run_loop(self):
        """Boucle principale du relay."""
        logger.info("OutboxRelay loop started")

        while not self._stop_event.is_set():
            try:
                self._process_batch()
            except Exception as e:
                logger.error(f"OutboxRelay error: {e}")

            # Attendre le prochain cycle
            self._stop_event.wait(self.poll_interval)

        logger.info("OutboxRelay loop ended")

    def _process_batch(self):
        """Traite un batch d'entrées outbox."""
        entries = self.event_bus.get_pending_outbox(limit=self.max_batch_size)

        for entry in entries:
            if self._stop_event.is_set():
                break

            self._send_webhook(entry)

    def _send_webhook(self, entry: OutboxEntry):
        """
        Envoie un webhook pour une entrée outbox.

        Args:
            entry: Entrée outbox à envoyer
        """
        # Extraire le host pour le circuit breaker
        host = self._extract_host(entry.target_url)
        circuit = get_circuit_breaker(
            f"webhook_{host}",
            failure_threshold=3,
            reset_timeout=60,
        )

        # Vérifier le circuit breaker
        if not circuit.can_execute():
            self.stats["circuit_open_skips"] += 1
            logger.debug(f"Circuit open for {host}, skipping webhook")
            return

        # Récupérer l'événement
        event = self.event_bus.get_event(entry.event_id)
        if not event:
            logger.warning(f"Event {entry.event_id} not found for outbox {entry.id}")
            return

        # Préparer le payload
        payload = {
            "event_id": event.event_id,
            "event_type": event.event_type.value,
            "source": event.source.value,
            "payload": event.payload,
            "created_at": event.created_at,
        }

        headers = {
            "Content-Type": "application/json",
            "X-Event-ID": event.event_id,
            "X-Event-Type": event.event_type.value,
            "X-Event-Source": event.source.value,
        }

        try:
            with httpx.Client(timeout=self.http_timeout) as client:
                response = client.post(
                    entry.target_url,
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()

            # Succès
            self.event_bus.mark_outbox_sent(entry.id)
            self.event_bus.mark_delivered(entry.event_id)
            circuit.record_success()
            self.stats["sent"] += 1
            logger.info(f"Webhook sent: {entry.event_id[:8]}... → {host}")

        except httpx.ConnectError as e:
            error = f"Connection refused: {host}"
            self._handle_failure(entry, error, circuit)

        except httpx.HTTPStatusError as e:
            error = f"HTTP {e.response.status_code}"
            self._handle_failure(entry, error, circuit)

        except Exception as e:
            error = str(e)
            self._handle_failure(entry, error, circuit)

    def _handle_failure(self, entry: OutboxEntry, error: str, circuit):
        """Gère un échec d'envoi."""
        # Calculer le délai de retry avec backoff exponentiel
        retry_delay = self.retry_base_delay * (2 ** entry.attempts)
        retry_delay = min(retry_delay, 300)  # Max 5 minutes

        self.event_bus.mark_outbox_failed(
            entry.id,
            error=error,
            retry_delay_seconds=retry_delay,
        )
        circuit.record_failure(error)

        if entry.attempts + 1 >= entry.max_attempts:
            self.stats["failed"] += 1
            logger.warning(f"Webhook definitively failed: {entry.event_id[:8]}... ({error})")
        else:
            self.stats["retried"] += 1
            logger.debug(f"Webhook retry scheduled: {entry.event_id[:8]}... (attempt {entry.attempts + 1})")

    def _extract_host(self, url: str) -> str:
        """Extrait le host d'une URL."""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc or "unknown"
        except Exception:
            return "unknown"

    def get_stats(self) -> Dict[str, Any]:
        """Retourne les statistiques du relay."""
        return {
            **self.stats,
            "running": self._running,
            "poll_interval": self.poll_interval,
        }


# Singleton global
_relay: Optional[OutboxRelay] = None


def get_outbox_relay(event_bus: Optional[EventBus] = None) -> OutboxRelay:
    """
    Récupère ou crée le relay singleton.

    Args:
        event_bus: EventBus à utiliser

    Returns:
        Instance OutboxRelay
    """
    global _relay
    if _relay is None:
        _relay = OutboxRelay(event_bus)
    return _relay


def start_outbox_relay(event_bus: Optional[EventBus] = None):
    """Démarre le relay singleton."""
    relay = get_outbox_relay(event_bus)
    relay.start()
    return relay


def stop_outbox_relay():
    """Arrête le relay singleton."""
    global _relay
    if _relay:
        _relay.stop()
