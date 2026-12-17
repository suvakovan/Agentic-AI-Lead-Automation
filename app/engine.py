"""One atomic CRM update per event. Outbound delivery remains simulated."""

import json
import os
import re
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .database import repository as repo
from .database.connection import connect, initialize
from .database.queries import Queries
from .database.repository import (
    TRANSITIONS, Conflict, Offline, Record, audit, issue, move, now, pack, record,
    snapshot,
)
from .extract import Extractor, Result, digest, redact
from .guardrails.action_policy import authorize_action
from .messaging.base import pick_recipient
from .messaging.whatsapp_provider import WhatsAppCloudProvider
from .policy import LABELS, acknowledgement, decide, message, screen
from .schema import Facts, Instagram, Lead, Website, WhatsApp
from .scoring.configuration import load_rubric
from .scoring.history import save as save_score
from .services.intake_projection import sync_intake

def corrections(text: str) -> list[str]:
    """Recognize explicit withdrawals without treating omitted answers as corrections."""
    fields = []
    if re.search(r"\b(?:no budget|(?:withdraw|withdrawn|cancelled|canceled).{0,25}(?:budget|funding)|budget.{0,20}(?:withdrawn|cancelled|unconfirmed))\b", text, re.I):
        fields.append("budget_inr")
    if re.search(r"\b(?:no deadline|timeline.{0,20}(?:unknown|withdrawn|unconfirmed)|deadline.{0,20}(?:cancelled|withdrawn))\b", text, re.I):
        fields.append("timeline_days")
    if re.search(r"\b(?:not (?:the |a )?(?:decision.maker|owner|founder)|no (?:purchasing |approval )?authority)\b", text, re.I):
        fields.append("role")
    return fields


CAP = 3
PROTECTED = {"Review", "Assigned", "Closed", "Time requested", "Opted out"}


def hold(db: sqlite3.Connection, lid: int, flag: str) -> None:
    current = repo.lead_row(db, lid)
    status = current["status"]
    if status == "Opted out":
        return
    if flag != "opt_out" and status in ("Closed", "Assigned", "Review"):
        if flag == "conflict":
            audit(db, lid, "identity_conflict")
            if status != "Closed":
                db.execute(
                    """UPDATE leads SET decision=json_set(decision,'$.flag','conflict'),
                       updated=? WHERE id=?""", (now(), lid)
                )
            db.execute(
                """UPDATE reviews SET reason='conflict'
                   WHERE lead=? AND status IN ('open','assigned')""", (lid,)
            )
        return
    facts = Facts.model_validate(current["fields"])
    if flag == "opt_out":
        facts = facts.model_copy(update={"risk": "opt_out"})
        decision = {**current["decision"], "route": "opt_out", "flag": "opt_out", "questions": [], "review_required": False}
        target = "Opted out"
        db.execute("UPDATE outbox SET state='cancelled' WHERE lead=? AND state='pending'", (lid,))
    else:
        decision = {**current["decision"], "route": "review", "flag": flag, "questions": [], "review_required": True}
        target = "Review"
    record(db, lid, facts, decision)
    move(db, lid, target)
    audit(db, lid, "action", action=decision["route"], reason=LABELS[flag])


def no_op() -> None:
    pass


class Engine:
    def __init__(
        self,
        path: str | Path,
        extractor: Extractor | None = None,
        write_hook: Callable[[], None] = no_op,
        send_hook: Callable[[], None] = no_op,
        *,
        max_attempts: int = 3,
    ) -> None:
        self.path = str(path)
        self.max_attempts = max_attempts
        self.extractor = extractor or Extractor()
        self.rubric = load_rubric(self.extractor.settings.scoring_rubric_path)
        self.write_hook, self.send_hook = write_hook, send_hook
        self.whatsapp_provider = WhatsAppCloudProvider(self.extractor.settings)
        initialize(self.path)
        self.crm = Queries(self.path)
        from .workflows.workflow_service import WorkflowService
        self.workflows = WorkflowService(self)

    def open(self) -> sqlite3.Connection:
        return connect(self.path)

    def transact(
        self, ref: str, fn: Callable[[sqlite3.Connection], Record],
        *, correlation_id: str | None = None,
    ) -> Record:
        for n in range(self.max_attempts):
            try:
                with closing(self.open()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    self.write_hook()
                    return fn(db)
            except (sqlite3.IntegrityError, sqlite3.ProgrammingError):
                raise
            except sqlite3.DatabaseError as exc:
                if isinstance(exc, sqlite3.OperationalError) and n + 1 < self.max_attempts:
                    time.sleep(0.05 * 2**n)
                    continue
                # A broken CRM cannot reliably persist its own failure log.
                try:
                    entry = {
                        "id": uuid4().hex,
                        "at": now(),
                        "stage": "crm",
                        "event_hash": digest(ref),
                        "attempts": n + 1,
                        "resolved": False,
                        "correlation_id": correlation_id,
                        "error": type(exc).__name__,
                    }
                    with open(self.path + ".queue", "a", encoding="utf8") as out:
                        out.write(pack(entry) + "\n")
                        out.flush()
                        os.fsync(out.fileno())
                except OSError:
                    raise Offline("CRM and error queue unavailable. Retry at source.") from None
                raise Offline("CRM temporarily unavailable. Retry the same event.") from None

    def send(self, db: sqlite3.Connection, lid: int, kind: str, body: str) -> bool:
        action_map = {
            "invite": "SEND_MEETING_INVITATION",
            "follow_up": "SEND_FOLLOW_UP",
            "acknowledge": "SEND_BOOKING_ACKNOWLEDGEMENT",
        }
        logical_action = action_map.get(kind, "SEND_CLARIFICATION")
        row = db.execute("SELECT status FROM leads WHERE id=?", (lid,)).fetchone()
        if row["status"] not in ("Scored", "Invited"):
            raise Conflict("Delivery blocked by status")
        old = db.execute(
            "SELECT state FROM outbox WHERE lead=? AND kind=?", (lid, kind)
        ).fetchone()
        if old:
            audit(db, lid, "action", action="suppressed", reason="Already processed this template")
            return old[0] == "logged"
        auth = authorize_action(db, lid, logical_action, kind=kind)
        if not auth.allowed:
            if auth.reason_code == "RATE_LIMIT_REACHED":
                hold(db, lid, "limit")
            else:
                audit(db, lid, "action", action="suppressed", reason=auth.reason_code)
            return False
        mid = repo.queue_message(db, lid, kind, body)
        row_info = db.execute(
            "SELECT o.channel, l.contact FROM outbox o JOIN leads l ON l.id=o.lead WHERE o.id=?",
            (mid,),
        ).fetchone()
        channel = row_info["channel"] if row_info else None
        contact = json.loads(row_info["contact"]) if row_info else {}
        use_whatsapp = channel == "whatsapp" and self.whatsapp_provider.configured
        recipient = pick_recipient(contact, "whatsapp") if use_whatsapp else None
        provider_ref: str | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                self.send_hook()
                if use_whatsapp:
                    if not recipient:
                        raise OSError("MissingWhatsAppRecipient")
                    res = self.whatsapp_provider.send(
                        recipient=recipient,
                        subject="Relay AI",
                        body=body,
                        idempotency_key=f"outbox:{lid}:{kind}",
                    )
                    if not res.delivered:
                        raise OSError(res.error_code or "WhatsAppDeliveryError")
                    provider_ref = res.provider_ref
            except OSError as exc:
                if attempt < self.max_attempts:
                    time.sleep(0.05 * 2**(attempt - 1))
                    continue
                repo.delivery(db, mid, attempt, False)
                issue(db, lid, "delivery", type(exc).__name__, attempt)
                hold(db, lid, "delivery")
                return False
            repo.delivery(db, mid, attempt, True)
            if use_whatsapp:
                audit(
                    db,
                    lid,
                    "action",
                    action=kind,
                    delivery="whatsapp",
                    provider_ref=provider_ref,
                    attempts=attempt,
                )
            else:
                audit(db, lid, "action", action=kind, delivery="simulated", attempts=attempt)
            return True
        raise ValueError("At least one delivery attempt is required")

    def ingest(
        self, item: Instagram | Website | WhatsApp, *, correlation_id: str | None = None
    ) -> Record:
        return self.workflows.ingest(item, correlation_id=correlation_id)

    def commit_event(self, lead: Lead, key: str, signature: str, legacy: tuple,
                     correlation_id: str, risk: str, prepared: Result | None) -> Record:
        """Re-read identity, consent and the receipt in the outbox transaction."""
        submission = lead.interaction()

        def apply(db: sqlite3.Connection) -> Record:
            saved = repo.replay(db, key, signature, legacy)
            if saved is not None:
                return saved
            # A rollback may rerun this closure after another event commits.
            # Always merge a fresh copy of the extracted facts.
            result = deepcopy(prepared)
            lid, prior, conflicts = repo.resolve(db, lead)
            db.execute("""UPDATE errors SET resolved=1, resolved_at=?, lead=?
                          WHERE stage='ingestion' AND reason=? AND resolved=0""",
                       (now(), lid, "ProcessingError_" + key[:32]))
            repo.capture(db, lead, lid, key, signature)
            audit(db, lid, "capture", source=lead.source, event=key[:12],
                  message_type=lead.message_type, correlation_id=correlation_id,
                  source_timestamp=submission["source_timestamp"],
                  provided_fields=list(lead.provided.model_dump(exclude_none=True)),
                  input_hash=digest(lead.text), characters=len(lead.text),
                  identifiers=list(lead.identities()), matched=prior is not None)
            if conflicts:
                if prepared:
                    self._audit_result(db, lid, key, lead, prepared, correlation_id, suppressed=True)
                for other in sorted(conflicts):
                    hold(db, other, "opt_out" if risk == "opt_out" else "conflict")
                save_score(db, lid, key, self.workflows.store.reserve_reference(key), prior)
                sync_intake(db, lead, lid, key, self.workflows.store.reserve_reference(key))
                return repo.finish(db, key, lid, "conflict", submission)
            protected = prior and prior["status"] in PROTECTED
            if prepared and protected:
                self._audit_result(db, lid, key, lead, prepared, correlation_id, suppressed=True)
            if protected:
                if risk == "opt_out":
                    hold(db, lid, "opt_out")
                elif risk != "normal" and prior["status"] == "Time requested":
                    hold(db, lid, risk)
                else:
                    audit(db, lid, "action", action="suppressed",
                          reason="Manual or terminal state", risk=risk)
            else:
                if prepared is None:
                    raise Conflict("Customer state changed. Review the event before retrying.")
                self._qualify(db, lid, lead, prior, result)
                self._audit_result(db, lid, key, lead, result, correlation_id)
            save_score(db, lid, key, self.workflows.store.reserve_reference(key), prior)
            sync_intake(db, lead, lid, key, self.workflows.store.reserve_reference(key))
            return repo.finish(db, key, lid, "matched" if prior else "new", submission)

        return self.transact(key, apply, correlation_id=correlation_id)

    def record_ingestion_failure(self, event: str, correlation_id: str) -> None:
        """Keep one sanitized incident for repeated failures of the same event."""
        def save(db: sqlite3.Connection) -> Record:
            reason = "ProcessingError_" + event[:32]
            if db.execute("SELECT 1 FROM events WHERE event=?", (event,)).fetchone():
                return {}
            updated = db.execute(
                """UPDATE errors SET attempts=attempts+1
                   WHERE stage='ingestion' AND reason=? AND resolved=0""", (reason,)
            )
            if not updated.rowcount:
                issue(db, None, "ingestion", reason, 1)
            return {}

        self.transact(event, save, correlation_id=correlation_id)

    def plan(self, lead: Lead, prior: Record | None, result: Result) -> tuple[Record, bool]:
        """Apply the existing qualification merge and scoring rules to a CRM snapshot."""
        facts, meta = result.facts, result.meta
        block = "failure" if meta.get("failed") else None
        combined = False
        if prior and not block and facts.risk == "normal" and facts.intent in (
            "project", "unclear"
        ):
            prev = Facts.model_validate(prior["fields"])
            if prev.intent == "project" and prior["status"] in ("Followed up", "Invited"):
                if self.extractor.mode != "replay":
                    merged = {**prev.model_dump(), **facts.model_dump(exclude_none=True)}
                    merged["intent"] = "project"
                    cleared = corrections(lead.text)
                    for field in cleared:
                        merged[field] = None
                    facts = Facts.model_validate(merged)
                    result.reassess(facts, self.extractor.settings.llm_review_threshold)
                    combined = True
                negative = re.search(
                    r"\b(no|not|never|cancel|withdraw|instead|changed)\b", lead.text.lower()
                )
                affirmative = (
                    facts.intent == "project" or facts.budget_inr is not None
                    or facts.timeline_days is not None or facts.role is not None
                    or facts.company is not None or facts.location is not None
                )
                if not negative and facts.need in (prev.need, None) and affirmative:
                    merged = facts.model_dump(exclude_none=True)
                    merged["intent"] = "project"
                    facts = Facts.model_validate({**prev.model_dump(), **merged})
                    result.reassess(facts, self.extractor.settings.llm_review_threshold)
                    combined = True
        cleared = corrections(lead.text) if self.extractor.mode != "replay" else []
        if prior and facts.risk != "normal" and prior["fields"].get("intent") == "project":
            facts = Facts.model_validate({**prior["fields"], "risk": facts.risk})
            result.facts = facts
        reachable = bool(lead.identities())
        qualification = result.qualification
        if (not block and facts.risk == "normal" and reachable
                and self.extractor.mode != "replay" and qualification.review_required):
            block = "low"
        options = {"rubric": self.rubric}
        if self.extractor.mode != "replay" and facts.risk == "normal":
            confirmed = facts.budget_inr is not None and (
                qualification.budget_currency == "INR" or bool(prior and
                facts.budget_inr == prior["fields"].get("budget_inr") and
                prior["decision"].get("budget_confirmed", True)))
            options.update(budget_confirmed=confirmed, currency="INR" if confirmed else None,
                           extraction_confidence=qualification.extraction_confidence,
                           ambiguities=qualification.ambiguities)
        decision = decide(facts, reachable, block, **options)
        decision["cleared_fields"] = cleared
        if prior and prior["status"] == "Invited" and decision["route"] in (
            "follow_up", "park"
        ):
            decision = decide(facts, True, "low", **options)
            decision["cleared_fields"] = cleared
        if self.extractor.mode != "replay" and decision["route"] in ("review", "follow_up"):
            if decision["flag"] in (None, "low", "no_contact"):
                decision["questions"] = qualification.clarification_questions
        return decision, combined

    def _qualify(self, db: sqlite3.Connection, lid: int, lead: Lead,
                 prior: Record | None, result: Result) -> None:
        move(db, lid, "Qualifying")
        decision, combined = self.plan(lead, prior, result)
        facts, meta = result.facts, result.meta
        if meta.get("failed"):
            issue(db, lid, "llm", meta["errors"][-1], meta["attempts"])
        if combined:
            audit(db, lid, "clarification", merged=True)
        move(db, lid, "Scored")
        record(db, lid, facts, decision)
        route = decision["route"]
        if route in ("invite", "follow_up"):
            if self.send(db, lid, route, message(facts, decision)):
                move(db, lid, "Invited" if route == "invite" else "Followed up")
        else:
            move(db, lid, {"review": "Review", "opt_out": "Opted out", "park": "Parked"}[route])
            audit(db, lid, "action", action=route,
                  reason=LABELS.get(decision["flag"], "No outbound message"))

    @staticmethod
    def _audit_result(db: sqlite3.Connection, lid: int, key: str, lead: Lead, result: Result,
                      correlation_id: str, *, suppressed: bool = False) -> None:
        final = repo.lead_row(db, lid)["decision"]
        public = result.qualification.model_dump(exclude={
            "supporting_evidence", "project_description", "timeline_description",
            "decision_maker_role",
        })
        for field in ("company", "location"):
            if public[field]:
                public[field] = "[masked]"
        audit(
            db, lid, "extraction", event=key, lead_id=lid, correlation_id=correlation_id,
            output=public, suppressed=suppressed,
            sanitized_input={"sha256": digest(lead.text), "characters": len(lead.text)},
            confidence=final.get("confidence"), final_decision=final, **result.meta,
        )

    def schedule(self, lid: int, when: datetime) -> Record:
        if when.utcoffset() is None:
            raise Conflict("A future time with a UTC offset is required")
        value = when.astimezone(timezone.utc).isoformat()

        def apply(db: sqlite3.Connection) -> Record:
            current = snapshot(db, lid)
            if current["status"] == "Time requested" and current["preference"] == value:
                return current
            if when <= datetime.now(timezone.utc):
                raise Conflict("A future time with a UTC offset is required")
            if current["status"] != "Invited":
                raise Conflict("Only invited leads can propose a time")
            db.execute(
                "UPDATE leads SET preference=?,owner='Scheduling' WHERE id=?", (value, lid)
            )
            audit(db, lid, "booking", platform="Google Meet", confirmation="pending")
            if self.send(db, lid, "acknowledge", acknowledgement()):
                move(db, lid, "Time requested")
            return snapshot(db, lid)

        return self.transact("slot:" + str(lid), apply)

    def take(self, lid: int, outcome: str | None = None, *,
             reviewer: str = "Sales reviewer", feedback: str | None = None) -> Record:
        def apply(db: sqlite3.Connection) -> Record:
            return repo.review(db, lid, outcome, reviewer, redact(feedback) if feedback else None)

        return self.transact("review:" + str(lid), apply)

    def get(self, lid: int) -> Record:
        return self.crm.get(lid)

    def summary(self) -> list[Record]:
        return self.crm.leads()[0]
