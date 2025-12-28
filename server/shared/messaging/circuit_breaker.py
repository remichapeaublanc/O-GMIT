"""
O-GMIT - Circuit Breaker Pattern
================================
Implémente le pattern Circuit Breaker pour résilience inter-briques.

États:
- CLOSED: Normal, les appels passent
- OPEN: Échecs détectés, fail-fast (pas d'appel)
- HALF_OPEN: Test de récupération

Usage:
    from shared.messaging import CircuitBreaker

    cb = CircuitBreaker("B2_PREP", failure_threshold=3, reset_timeout=60)

    if cb.can_execute():
        try:
            result = call_b2_api()
            cb.record_success()
        except Exception as e:
            cb.record_failure()
    else:
        # Circuit ouvert, fallback ou skip
        logger.warning("Circuit open, skipping call to B2")
"""

import logging
import threading
from enum import Enum
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    """États du circuit breaker."""
    CLOSED = "CLOSED"       # Normal, appels autorisés
    OPEN = "OPEN"           # Bloqué, fail-fast
    HALF_OPEN = "HALF_OPEN" # Test de récupération


@dataclass
class CircuitBreaker:
    """
    Circuit Breaker pour appels inter-briques.

    Protège contre les cascades d'erreurs en bloquant
    les appels vers un service défaillant.
    """
    name: str
    failure_threshold: int = 3          # Échecs avant ouverture
    reset_timeout: int = 60             # Secondes avant test
    half_open_max_calls: int = 1        # Appels en half-open

    # État interne
    state: CircuitState = field(default=CircuitState.CLOSED)
    failure_count: int = field(default=0)
    success_count: int = field(default=0)
    last_failure_time: Optional[datetime] = field(default=None)
    last_state_change: datetime = field(default_factory=datetime.utcnow)
    half_open_calls: int = field(default=0)

    # Thread safety
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self):
        """Initialisation post-dataclass."""
        self._lock = threading.Lock()

    def can_execute(self) -> bool:
        """
        Vérifie si un appel peut être effectué.

        Returns:
            True si l'appel est autorisé
        """
        with self._lock:
            if self.state == CircuitState.CLOSED:
                return True

            if self.state == CircuitState.OPEN:
                # Vérifier si le timeout est passé
                if self._should_try_reset():
                    self._transition_to(CircuitState.HALF_OPEN)
                    return True
                return False

            if self.state == CircuitState.HALF_OPEN:
                # Limiter les appels en half-open
                if self.half_open_calls < self.half_open_max_calls:
                    self.half_open_calls += 1
                    return True
                return False

            return False

    def record_success(self):
        """Enregistre un appel réussi."""
        with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                # Succès en half-open → fermer le circuit
                self._transition_to(CircuitState.CLOSED)
                logger.info(f"CircuitBreaker '{self.name}': HALF_OPEN → CLOSED (recovered)")

            # Reset compteurs
            self.failure_count = 0
            self.success_count += 1

    def record_failure(self, error: Optional[str] = None):
        """
        Enregistre un appel échoué.

        Args:
            error: Message d'erreur (pour logging)
        """
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = datetime.utcnow()

            if self.state == CircuitState.HALF_OPEN:
                # Échec en half-open → rouvrir le circuit
                self._transition_to(CircuitState.OPEN)
                logger.warning(
                    f"CircuitBreaker '{self.name}': HALF_OPEN → OPEN "
                    f"(test failed: {error})"
                )

            elif self.state == CircuitState.CLOSED:
                if self.failure_count >= self.failure_threshold:
                    # Trop d'échecs → ouvrir le circuit
                    self._transition_to(CircuitState.OPEN)
                    logger.warning(
                        f"CircuitBreaker '{self.name}': CLOSED → OPEN "
                        f"(threshold {self.failure_threshold} reached)"
                    )

    def _should_try_reset(self) -> bool:
        """Vérifie si le timeout de reset est passé."""
        if self.last_state_change is None:
            return True
        elapsed = (datetime.utcnow() - self.last_state_change).total_seconds()
        return elapsed >= self.reset_timeout

    def _transition_to(self, new_state: CircuitState):
        """Effectue une transition d'état."""
        old_state = self.state
        self.state = new_state
        self.last_state_change = datetime.utcnow()

        if new_state == CircuitState.CLOSED:
            self.failure_count = 0
            self.half_open_calls = 0
        elif new_state == CircuitState.HALF_OPEN:
            self.half_open_calls = 0

        logger.debug(f"CircuitBreaker '{self.name}': {old_state} → {new_state}")

    def reset(self):
        """Force le reset du circuit (pour admin/debug)."""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self.failure_count = 0
            self.success_count = 0
            logger.info(f"CircuitBreaker '{self.name}': force reset to CLOSED")

    def get_status(self) -> Dict[str, Any]:
        """Retourne le statut actuel du circuit."""
        with self._lock:
            return {
                "name": self.name,
                "state": self.state.value,
                "failure_count": self.failure_count,
                "success_count": self.success_count,
                "last_failure": self.last_failure_time.isoformat() if self.last_failure_time else None,
                "last_state_change": self.last_state_change.isoformat() if self.last_state_change else None,
            }


# Registry global des circuit breakers
_circuit_breakers: Dict[str, CircuitBreaker] = {}
_registry_lock = threading.Lock()


def get_circuit_breaker(
    name: str,
    failure_threshold: int = 3,
    reset_timeout: int = 60,
) -> CircuitBreaker:
    """
    Récupère ou crée un circuit breaker.

    Args:
        name: Nom unique (ex: "B2_PREP", "B1_BACKUP")
        failure_threshold: Nombre d'échecs avant ouverture
        reset_timeout: Secondes avant test de récupération

    Returns:
        Instance CircuitBreaker
    """
    global _circuit_breakers

    with _registry_lock:
        if name not in _circuit_breakers:
            _circuit_breakers[name] = CircuitBreaker(
                name=name,
                failure_threshold=failure_threshold,
                reset_timeout=reset_timeout,
            )
            logger.info(f"CircuitBreaker '{name}' created (threshold={failure_threshold}, timeout={reset_timeout}s)")

        return _circuit_breakers[name]


def get_all_circuit_breakers() -> Dict[str, Dict[str, Any]]:
    """Retourne le statut de tous les circuit breakers."""
    with _registry_lock:
        return {name: cb.get_status() for name, cb in _circuit_breakers.items()}
