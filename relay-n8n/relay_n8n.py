"""Send one explicit synthetic test through a configured Relay n8n gateway."""
import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.config import load_settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=("website", "instagram"), default="website")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--event-id", help="Reuse this ID to retry an uncertain result")
    args = parser.parse_args()
    settings = load_settings()
    token = settings.workflow_reviewer_token.get_secret_value()
    if not token.strip():
        raise SystemExit("Set WORKFLOW_REVIEWER_TOKEN privately before testing.")
    path = Path(__file__).parent / "samples" / (args.source + ".json")
    payload = json.loads(path.read_text(encoding="utf8"))
    key = "mid" if args.source == "instagram" else "submission_id"
    payload[key] = args.event_id or "n8n-demo-" + uuid4().hex
    print("Synthetic event ID:", payload[key], flush=True)
    try:
        with httpx.Client(timeout=250, trust_env=False) as client:
            response = client.post(f"http://127.0.0.1:{args.port}/api/v1/integrations/n8n/{args.source}",
                                   headers={"Authorization": "Bearer " + token}, json=payload)
        if response.status_code != 200:
            print("Gateway request failed with HTTP", response.status_code)
            raise SystemExit(1)
        data = response.json()
        print(json.dumps({key: data.get(key) for key in (
            "integration_id", "lead_id", "workflow_id", "workflow_status", "score", "status", "next_action"
        )}, indent=2))
    except httpx.HTTPError:
        raise SystemExit("Relay gateway is unavailable. Outcome may be unknown.") from None


if __name__ == "__main__":
    main()
