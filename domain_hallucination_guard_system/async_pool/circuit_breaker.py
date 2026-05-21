"""Circuit breaker with CLOSED/OPEN/HALF_OPEN states."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from time import monotonic
from typing import Any, Dict


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    """Thread-safe breaker for external service calls."""

    name: str = "external_checker"
    failure_threshold: int = 5
    cooldown_seconds: int = 15
    half_open_max_calls: int = 1

    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    opened_at: float | None = None
    _half_open_in_flight: int = 0
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def allow_request(self) -> bool:
        with self._lock:
            now = monotonic()

            if self.state == CircuitState.CLOSED:
                return True

            if self.state == CircuitState.OPEN:
                if self.opened_at is not None and (now - self.opened_at) >= float(self.cooldown_seconds):
                    self.state = CircuitState.HALF_OPEN
                    self._half_open_in_flight = 0
                else:
                    return False

            if self.state == CircuitState.HALF_OPEN:
                if self._half_open_in_flight >= max(1, self.half_open_max_calls):
                    return False
                self._half_open_in_flight += 1
                return True

            return False

    def record_success(self) -> None:
        with self._lock:
            if self.state == CircuitState.HALF_OPEN and self._half_open_in_flight > 0:
                self._half_open_in_flight -= 1

            self.failure_count = 0
            self.state = CircuitState.CLOSED
            self.opened_at = None
            self._half_open_in_flight = 0

    def record_failure(self) -> None:
        with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                if self._half_open_in_flight > 0:
                    self._half_open_in_flight -= 1
                self._open_locked()
                return

            self.failure_count += 1
            if self.failure_count >= max(1, self.failure_threshold):
                self._open_locked()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "state": self.state.value,
                "failure_count": self.failure_count,
                "opened_at_monotonic": self.opened_at,
                "cooldown_seconds": self.cooldown_seconds,
                "half_open_max_calls": self.half_open_max_calls,
            }

    def _open_locked(self) -> None:
        self.state = CircuitState.OPEN
        self.opened_at = monotonic()
        self._half_open_in_flight = 0
