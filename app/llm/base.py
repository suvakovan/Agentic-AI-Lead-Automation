"""Public provider abstractions for the qualification pipeline."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Reply:
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class Provider(Protocol):
    name: str
    model: str

    def infer(self, system: str, user: str, *, native: bool) -> Reply:
        """Run one structured or unstructured inference."""
