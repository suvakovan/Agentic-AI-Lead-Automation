"""Exercise simulated webhooks using only synthetic fixtures and loopback HTTP."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import httpx

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
SCENARIOS = (
    "instagram", "website", "cross-channel", "replay", "incomplete",
    "multilingual", "adversarial", "batch",
)


def inputs(scenario: str) -> list[Path]:
    if scenario == "batch":
        return [p for group in SCENARIOS[:-1] for p in inputs(group)]
    if scenario == "replay":
        return [SAMPLES / "duplicates/replay.json"] * 2
    if scenario == "cross-channel":
        return sorted((SAMPLES / "duplicates").glob("0*.json"))
    return sorted((SAMPLES / scenario).glob("*.json"))


def simulate(client: httpx.Client, scenario: str) -> bool:
    paths = inputs(scenario)
    passed = bool(paths)
    seen: dict[str, int] = {}
    print("Result HTTP Source     Event                    Lead  Status          Duplicate  Time")
    for path in paths:
        body = json.loads(path.read_text(encoding="utf8"))
        source = "instagram" if "mid" in body else "website"
        event = body.get("mid") or body["submission_id"]
        start = perf_counter()
        code = "-"
        try:
            response = client.post(f"/webhooks/{source}", json=body)
            code = str(response.status_code)
            response.raise_for_status()
            data = response.json()
            ok = (
                data["success"] and data["event_id"] == event
                and data["source"] == source and data["lead_id"] > 0
            )
            if event in seen:
                ok = ok and data["lead_id"] == seen[event]
                if path.stem == "replay":
                    ok = ok and data["duplicate"] == "replay"
                else:
                    ok = ok and data["duplicate"] in ("matched", "replay")
            seen[event] = data["lead_id"]
            if path.parent.name == "adversarial":
                expected = "Opted out" if path.stem == "opt_out" else "Review"
                ok = ok and data["status"] == expected and not data["messages"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            ok = False
            data = {}
        elapsed = (perf_counter() - start) * 1000
        passed = passed and ok
        print(
            f"{'OK' if ok else 'FAIL':6} {code:4} {source:10} {event:24} "
            f"{data.get('lead_id', '-'):>4}  {data.get('status', '-'):15} "
            f"{data.get('duplicate', '-'):10} {elapsed:.1f} ms"
        )
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default="batch")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Use a port from 1 through 65535.")
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=35
    ) as client:
        return 0 if simulate(client, args.scenario) else 1


if __name__ == "__main__":
    raise SystemExit(main())
