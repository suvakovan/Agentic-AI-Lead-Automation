"""Explicit one-attempt NVIDIA check. Never run on import or during test discovery."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings
from app.extract import Extractor
from app.schema import Website, normalize


def main() -> int:
    settings = load_settings().model_copy(update={
        "mode": "live", "llm_provider": "nvidia", "llm_max_attempts": 1,
    })
    print("Provider NVIDIA NIM")
    print("Model", settings.nvidia_model)
    if not settings.nvidia_api_key.get_secret_value().strip():
        print("PENDING. Configure NVIDIA_API_KEY to enable the live check.")
        return 2
    agent = Extractor(settings.prompt_version, "live", settings=settings)
    lead = normalize(Website(submission_id="connection-check", form={
        "message": "I need a business website within 15 days. My budget is 80000 INR.",
    }))
    result = agent.qualify(lead)
    print("Latency (ms)", result.meta["latency_ms"])
    if result.meta.get("failed"):
        print("FAILED.", result.meta["errors"][-1])
        return 1
    print(result.qualification.model_dump_json(indent=2))
    facts = result.facts
    if (facts.need, facts.budget_inr, facts.timeline_days, facts.intent) != (
        "website", 80000, 15, "project"
    ):
        print("FAILED. The response did not recover the synthetic project facts.")
        return 1
    print("SUCCESS. Live NVIDIA response validated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
