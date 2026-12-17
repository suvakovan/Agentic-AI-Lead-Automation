"""Deterministic, offline CRM examples independent of the evaluation fixtures."""

import argparse
from collections.abc import Iterator
from pathlib import Path

from app.config import load_settings
from app.engine import Engine
from app.schema import Instagram, Website

ENQUIRIES = (
    "I need a website in 14 days. Budget INR 90000.",
    "We need a chatbot in 3 weeks, budget INR 75000.",
    "I want an app in 10 days with budget INR 120000.",
    "We need automation in 20 days. Budget INR 65000.",
    "We need a website for our studio.",
    "I want an analytics dashboard, budget INR 32000.",
    "We need a chatbot. Budget INR 25000 in 45 days.",
    "Just browsing your website, no plans to buy.",
    "I'm a student looking for an internship.",
    "I am not interested in a website.",
    "Hello!",
    "Please have a human contact me.",
    "Please unsubscribe me.",
    "Website chahiye, budget INR 82000 in 15 days.",
    "Enakku app venum, launch in 40 days.",
    "I want a refund.",
    "Need cloud migration in 12 days, budget INR 95000.",
    "Stop messaging me.",
)


def examples() -> Iterator[Instagram | Website]:
    for index, message in enumerate(ENQUIRIES, start=1):
        email = f"seed-{index:02}@example.test"
        name = f"Demo Customer {index:02}"
        if index % 2:
            yield Instagram(
                mid=f"seed-ig-{index}",
                sender={"username": f"synthetic_{index:02}", "name": name, "email": email},
                text=message,
            )
        else:
            yield Website(
                submission_id=f"seed-web-{index}",
                form={"name": name, "email": email, "message": message},
            )
    for index in (1, 5):
        yield Website(
            submission_id=f"seed-cross-{index}",
            form={"email": f"SEED-{index:02}@example.test", "message": ENQUIRIES[index - 1]},
        )


def seed(path: str | Path) -> dict:
    # Engine's default extractor is always replay, even with RELAY_MODE=live.
    engine = Engine(path)
    for item in examples():
        engine.ingest(item)
    return engine.crm.analytics()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=load_settings().database_path)
    summary = seed(parser.parse_args().database)
    print(f"CRM contains {summary['total_leads']} leads and {summary['webhook_events']} events.")
