"""Deterministic sales representative assignment and workload management."""
from sqlite3 import Connection

from app.database import repository as repo
from app.policies.handover_policy import NEED_EXPERTISE
from app.policies.review_transitions import ACTIVE_TICKET_STATUSES
from app.schemas.representative import AvailabilityUpdate, RepresentativeCreate
from app.services.notification_service import notify


class SalesAssignmentService:
    def create_rep(self, db: Connection, data: RepresentativeCreate) -> dict:
        now = repo.now()
        try:
            cur = db.execute(
                """INSERT INTO sales_representatives(
                       full_name, email, role, department, expertise,
                       availability_status, maximum_active_leads, is_active, created_at, updated_at
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    data.full_name,
                    data.email.lower(),
                    data.role,
                    data.department,
                    data.expertise,
                    "AVAILABLE",
                    data.maximum_active_leads,
                    1,
                    now,
                    now,
                ),
            )
        except Exception as exc:
            raise repo.Conflict("Representative email already exists.") from exc
        return dict(db.execute("SELECT * FROM sales_representatives WHERE id=?", (cur.lastrowid,)).fetchone())

    def get_rep(self, db: Connection, rep_id: int) -> dict:
        row = db.execute("SELECT * FROM sales_representatives WHERE id=?", (rep_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Representative not found")
        return dict(row)

    def list_reps(self, db: Connection) -> list[dict]:
        rows = db.execute("SELECT * FROM sales_representatives ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def update_availability(self, db: Connection, rep_id: int, data: AvailabilityUpdate) -> dict:
        self.get_rep(db, rep_id)
        db.execute(
            "UPDATE sales_representatives SET availability_status=?, is_active=?, updated_at=? WHERE id=?",
            (data.availability_status, int(data.is_active), repo.now(), rep_id),
        )
        return self.get_rep(db, rep_id)

    def rep_workload(self, db: Connection, rep_id: int) -> dict:
        rep = self.get_rep(db, rep_id)
        placeholders = ",".join("?" for _ in ACTIVE_TICKET_STATUSES)
        active = db.execute(
            f"SELECT count(*) FROM human_handover_tickets WHERE assigned_to=? AND status IN ({placeholders})",
            (rep_id, *ACTIVE_TICKET_STATUSES),
        ).fetchone()[0]
        return {
            "representative_id": rep_id,
            "full_name": rep["full_name"],
            "active_tickets": active,
            "maximum_active_leads": rep["maximum_active_leads"],
            "utilization": round(active / max(1, rep["maximum_active_leads"]), 3),
        }

    def auto_assign(
        self,
        db: Connection,
        *,
        ticket_id: int,
        lead_id: int,
        need: str | None,
    ) -> dict | None:
        wanted_expertise = NEED_EXPERTISE.get(need or "", "")
        reps = db.execute(
            "SELECT * FROM sales_representatives WHERE is_active=1 AND availability_status='AVAILABLE' ORDER BY id ASC"
        ).fetchall()
        placeholders = ",".join("?" for _ in ACTIVE_TICKET_STATUSES)
        candidates: list[tuple[int, float, int, dict]] = []
        for r in reps:
            rep = dict(r)
            active = db.execute(
                f"SELECT count(*) FROM human_handover_tickets WHERE assigned_to=? AND status IN ({placeholders})",
                (rep["id"], *ACTIVE_TICKET_STATUSES),
            ).fetchone()[0]
            if active >= rep["maximum_active_leads"]:
                continue
            expertise_rank = 0 if wanted_expertise and wanted_expertise.lower() in rep["expertise"].lower() else 1
            norm_load = active / max(1, rep["maximum_active_leads"])
            candidates.append((expertise_rank, norm_load, rep["id"], rep))

        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        chosen = candidates[0][3]
        now = repo.now()
        db.execute(
            """UPDATE human_handover_tickets
               SET assigned_to=?, status='ASSIGNED', assigned_at=?, version=version+1, updated_at=?
               WHERE id=? AND assigned_to IS NULL""",
            (chosen["id"], now, now, ticket_id),
        )
        db.execute(
            """INSERT INTO assignment_history(lead_id, ticket_id, previous_owner, new_owner, assigned_by, assignment_reason, created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (lead_id, ticket_id, None, chosen["id"], "SYSTEM_AUTO", f"Matched workload/expertise ({chosen['expertise']})", now),
        )
        notify(
            db,
            lead_id=lead_id,
            ticket_id=ticket_id,
            event_type="TICKET_ASSIGNED",
            recipient=chosen["email"],
            message=f"Ticket #{ticket_id} auto-assigned for lead #{lead_id}.",
            idempotency_key=f"assign:{ticket_id}:{chosen['id']}:1",
        )
        return chosen

    def claim_ticket(
        self,
        db: Connection,
        *,
        ticket_id: int,
        rep_id: int,
        expected_version: int,
    ) -> dict:
        rep = self.get_rep(db, rep_id)
        now = repo.now()
        cur = db.execute(
            """UPDATE human_handover_tickets
               SET assigned_to=?, status='ASSIGNED', assigned_at=?, version=version+1, updated_at=?
               WHERE id=? AND version=? AND assigned_to IS NULL AND status='PENDING'""",
            (rep_id, now, now, ticket_id, expected_version),
        )
        if cur.rowcount == 0:
            raise repo.Conflict("Ticket cannot be claimed (already assigned or stale version).")
        ticket = dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())
        db.execute(
            """INSERT INTO assignment_history(lead_id, ticket_id, previous_owner, new_owner, assigned_by, assignment_reason, created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (ticket["lead_id"], ticket_id, None, rep_id, rep["email"], "Claimed from queue", now),
        )
        return ticket

    def assign_ticket(
        self,
        db: Connection,
        *,
        ticket_id: int,
        rep_id: int,
        assigned_by: str,
        reason: str,
        expected_version: int,
    ) -> dict:
        rep = self.get_rep(db, rep_id)
        row = db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise repo.NotFound("Ticket not found")
        prev_owner = row["assigned_to"]
        now = repo.now()
        cur = db.execute(
            """UPDATE human_handover_tickets
               SET assigned_to=?, status='ASSIGNED', assigned_at=coalesce(assigned_at, ?),
                   version=version+1, updated_at=?
               WHERE id=? AND version=?""",
            (rep_id, now, now, ticket_id, expected_version),
        )
        if cur.rowcount == 0:
            raise repo.Conflict("Stale ticket version during assignment.")
        db.execute(
            """INSERT INTO assignment_history(lead_id, ticket_id, previous_owner, new_owner, assigned_by, assignment_reason, created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (row["lead_id"], ticket_id, prev_owner, rep_id, assigned_by, reason, now),
        )
        notify(
            db,
            lead_id=row["lead_id"],
            ticket_id=ticket_id,
            event_type="TICKET_REASSIGNED" if prev_owner else "TICKET_ASSIGNED",
            recipient=rep["email"],
            message=f"Ticket #{ticket_id} assigned to {rep['full_name']}: {reason}",
            idempotency_key=f"assign:{ticket_id}:{rep_id}:{expected_version + 1}",
        )
        return dict(db.execute("SELECT * FROM human_handover_tickets WHERE id=?", (ticket_id,)).fetchone())
