"""Circuit breaker léger en mémoire (CLOSED -> OPEN -> HALF_OPEN -> CLOSED)."""
from enum import Enum
import threading
import time


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Protège le service contre un microservice distant temporairement indisponible."""

    def __init__(
        self,
        name: str,
        failure_threshold: int = 3,
        recovery_timeout: float = 15.0,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._half_open_in_flight = False
        self._lock = threading.Lock()

    @property
    def state(self) -> CircuitState:
        with self._lock:
            self._maybe_transition_to_half_open()
            return self._state

    def _maybe_transition_to_half_open(self) -> None:
        if (
            self._state == CircuitState.OPEN
            and (time.monotonic() - self._opened_at) >= self.recovery_timeout
        ):
            self._state = CircuitState.HALF_OPEN
            self._half_open_in_flight = False

    def allow_request(self) -> bool:
        """Retourne True si l'appel vers le service distant est autorisé."""
        with self._lock:
            self._maybe_transition_to_half_open()
            if self._state == CircuitState.CLOSED:
                return True
            if self._state == CircuitState.HALF_OPEN and not self._half_open_in_flight:
                self._half_open_in_flight = True
                return True
            return False

    def record_success(self) -> None:
        """Signale une réponse valide : referme le circuit."""
        with self._lock:
            self._failures = 0
            self._state = CircuitState.CLOSED
            self._half_open_in_flight = False

    def record_failure(self) -> None:
        """Signale un échec technique : ouvre le circuit au seuil atteint."""
        with self._lock:
            self._failures += 1
            self._half_open_in_flight = False
            if (
                self._state == CircuitState.HALF_OPEN
                or self._failures >= self.failure_threshold
            ):
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        """Réinitialise le circuit breaker (utile pour les tests)."""
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._opened_at = 0.0
            self._half_open_in_flight = False
