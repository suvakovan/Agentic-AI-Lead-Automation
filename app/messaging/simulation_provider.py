"""Deterministic simulation message delivery provider."""
from collections.abc import Callable
from uuid import uuid4

from app.messaging.base import DeliveryResult


def _no_op() -> None:
    pass


class SimulationDeliveryProvider:
    name = "simulation"
    mode = "simulation"

    def __init__(self, send_hook: Callable[[], None] = _no_op) -> None:
        self.send_hook = send_hook

    def send(
        self,
        *,
        recipient: str,
        subject: str,
        body: str,
        idempotency_key: str,
    ) -> DeliveryResult:
        try:
            self.send_hook()
        except OSError as exc:
            return DeliveryResult(
                delivered=False,
                provider=self.name,
                mode=self.mode,
                provider_ref=None,
                status="failed",
                error_code=type(exc).__name__,
            )
        return DeliveryResult(
            delivered=True,
            provider=self.name,
            mode=self.mode,
            provider_ref=f"SIM-MSG-{uuid4().hex[:10].upper()}",
            status="simulated_sent",
        )
