"""Lightweight per-provider circuit breaker (CLOSED -> OPEN -> HALF_OPEN)."""
import threading
import time
from typing import Literal

BreakerState = Literal["CLOSED", "OPEN", "HALF_OPEN"]


class CircuitBreaker:
    """Thread-safe per-provider circuit breaker."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 60.0,
        half_open_max_probes: int = 1,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self.half_open_max_probes = half_open_max_probes
        self._lock = threading.Lock()
        self._state: BreakerState = "CLOSED"
        self._consecutive_failures = 0
        self._opened_at: float | None = None
        self._half_open_probes = 0

    @property
    def state(self) -> BreakerState:
        with self._lock:
            self._maybe_transition_to_half_open()
            return self._state

    def _maybe_transition_to_half_open(self) -> None:
        if self._state == "OPEN" and self._opened_at is not None:
            if (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
                self._state = "HALF_OPEN"
                self._half_open_probes = 0

    def allow_request(self) -> bool:
        with self._lock:
            self._maybe_transition_to_half_open()
            if self._state == "CLOSED":
                return True
            if self._state == "OPEN":
                return False
            if self._half_open_probes < self.half_open_max_probes:
                self._half_open_probes += 1
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self._state = "CLOSED"
            self._consecutive_failures = 0
            self._opened_at = None
            self._half_open_probes = 0

    def record_failure(self) -> None:
        with self._lock:
            if self._state == "HALF_OPEN":
                self._state = "OPEN"
                self._opened_at = time.monotonic()
                self._consecutive_failures = self.failure_threshold
                return
            self._consecutive_failures += 1
            if self._consecutive_failures >= self.failure_threshold:
                self._state = "OPEN"
                self._opened_at = time.monotonic()

    def snapshot(self) -> dict:
        with self._lock:
            self._maybe_transition_to_half_open()
            return {
                "provider": self.name,
                "state": self._state,
                "consecutive_failures": self._consecutive_failures,
                "failure_threshold": self.failure_threshold,
                "recovery_timeout_seconds": self.recovery_timeout_seconds,
            }
