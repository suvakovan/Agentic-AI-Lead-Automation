"""Evidence grounding checks preventing unsupported AI-generated facts from scoring."""
from app.agents.evidence import Signals, verify
from app.schema import Facts
from app.schemas.intake import Provided


def verify_grounded_facts(
    facts: Facts,
    signals: Signals,
    sanitized_text: str,
    provided: Provided,
) -> tuple[bool, list[str]]:
    """Verify extracted facts against literal evidence; return (ok, reasons)."""
    try:
        verify(facts, signals, sanitized_text, provided)
        return True, []
    except ValueError as exc:
        return False, [str(exc)]
