"""Offline scoring improvement analysis from human review feedback."""
import argparse
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings
from app.database.connection import initialize, read_transaction
from app.services.feedback_service import FeedbackService


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=None)
    parser.add_argument("--min-samples", type=int, default=10)
    args = parser.parse_args()
    db_path = args.database or load_settings().database_path
    initialize(db_path)
    with read_transaction(db_path) as db:
        report = FeedbackService().analyze_for_scoring_improvement(db, min_samples=args.min_samples)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
