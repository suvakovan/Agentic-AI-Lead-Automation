"""Seed five synthetic sales representatives for development and demonstrations."""
import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings
from app.database.connection import initialize
from app.engine import Engine
from app.schemas.representative import RepresentativeCreate
from app.services.assignment_service import SalesAssignmentService

SYNTHETIC_REPS = [
    RepresentativeCreate(
        full_name="Aarav Mehta",
        email="aarav.mehta@relay-demo.test",
        role="SALES_REP",
        department="Engineering Sales",
        expertise="AI and Automation",
        maximum_active_leads=5,
    ),
    RepresentativeCreate(
        full_name="Diya Nair",
        email="diya.nair@relay-demo.test",
        role="SALES_REP",
        department="Web & Mobile",
        expertise="Website Development",
        maximum_active_leads=5,
    ),
    RepresentativeCreate(
        full_name="Kabir Rao",
        email="kabir.rao@relay-demo.test",
        role="SALES_REP",
        department="Web & Mobile",
        expertise="Mobile Application Development",
        maximum_active_leads=5,
    ),
    RepresentativeCreate(
        full_name="Meera Krishnan",
        email="meera.krishnan@relay-demo.test",
        role="SALES_MANAGER",
        department="Enterprise",
        expertise="Cloud Solutions",
        maximum_active_leads=8,
    ),
    RepresentativeCreate(
        full_name="Rohan Verma",
        email="rohan.verma@relay-demo.test",
        role="ADMIN",
        department="Operations",
        expertise="Customer Support",
        maximum_active_leads=10,
    ),
]


def seed_reps(engine: Engine) -> int:
    service = SalesAssignmentService()
    created = 0

    def apply(db):
        nonlocal created
        for rep in SYNTHETIC_REPS:
            if not db.execute("SELECT 1 FROM sales_representatives WHERE email=?", (rep.email,)).fetchone():
                service.create_rep(db, rep)
                created += 1
        return created

    return engine.transact("seed-reps", apply)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=None)
    args = parser.parse_args()
    db_path = args.database or load_settings().database_path
    initialize(db_path)
    eng = Engine(db_path)
    count = seed_reps(eng)
    print(f"Seeded {count} synthetic sales representatives in {db_path}.")


if __name__ == "__main__":
    main()
