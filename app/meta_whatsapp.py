"""Dedicated local receiver for signed Meta WhatsApp Cloud API webhooks."""
import asyncio
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import time

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from app.actions.action_router import ActionRouter
from app.adapters import normalize
from app.config import Settings, load_settings
from app.conversations.conversation_manager import get_or_create_conversation
from app.conversations.reply_handler import classify_reply
from app.database import repository as repo
from app.database.connection import read_transaction
from app.messaging.whatsapp_provider import WhatsAppCloudProvider
from app.policy import SERVICES
from app.schemas.intake import Contact, WhatsApp
from app.services.bootstrap import build_engine
from app.utils.normalization import clean_text, mobile, screen_text

MAX_BODY = 1024 * 1024


def _parse_timestamp(value: object) -> datetime | None:
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if type(value) is int:
        return datetime.fromtimestamp(value, timezone.utc)
    return None


def _extract_contact_names(value: dict) -> dict[str, str]:
    names: dict[str, str] = {}
    contacts = value.get("contacts")
    if not isinstance(contacts, list):
        return names
    for contact in contacts:
        if not isinstance(contact, dict):
            continue
        wa_id = contact.get("wa_id")
        profile = contact.get("profile")
        if isinstance(wa_id, str) and isinstance(profile, dict) and isinstance(profile.get("name"), str):
            cleaned = clean_text(profile["name"])[:100]
            if cleaned:
                names[wa_id] = cleaned
    return names


def _handle_reply(
    db: sqlite3.Connection,
    action_router: ActionRouter,
    prior: dict,
    item: WhatsApp,
) -> dict:
    res = action_router.process_reply(
        db,
        lead_id=prior["id"],
        channel="whatsapp",
        text=item.text,
        event_id=item.mid,
    )
    if res.get("duplicate"):
        return res
    recipient = prior["contact"].get("phone")
    if not recipient:
        return res
    service = SERVICES.get(prior["fields"].get("need"), "project")
    booking = res.get("booking") if isinstance(res.get("booking"), dict) else None
    clarify_text: str | None = None
    if res.get("action") == "BOOKING_FLOW" and booking and booking.get("status") == "clarification_needed":
        clarify_text = str(booking.get("message") or "Please share your preferred date, time and time zone.")
    elif res.get("action") == "CLARIFY":
        clarify_text = "Please share your preferred date, time and time zone (for example: Tomorrow at 3 PM IST)."
    if clarify_text:
        conv = get_or_create_conversation(db, lead_id=prior["id"], channel="whatsapp")
        action_router.delivery.send_templated(
            db,
            lead_id=prior["id"],
            conversation_id=conv["id"],
            channel="whatsapp",
            recipient=recipient,
            action="SEND_CLARIFICATION",
            kind=f"wa-clarify:{item.mid}",
            template_id="clarification",
            variables={"service": service, "questions": clarify_text},
            idempotency_key=f"wa-clarify:{item.mid}",
            bypass_outbox_kind_cap=True,
        )
    return res


def create(
    settings: Settings | None = None,
    *,
    whatsapp_transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    config = settings or load_settings()
    token = config.whatsapp_verify_token.get_secret_value()
    secret = config.whatsapp_app_secret.get_secret_value()
    phone_number_id = config.whatsapp_phone_number_id
    if not token.strip() or not secret.strip() or not phone_number_id.strip():
        raise RuntimeError(
            "Configure WHATSAPP_VERIFY_TOKEN, WHATSAPP_APP_SECRET and WHATSAPP_PHONE_NUMBER_ID."
        )

    engine = build_engine(config)
    if whatsapp_transport is not None:
        engine.whatsapp_provider = WhatsAppCloudProvider(config, transport=whatsapp_transport)
    action_router = ActionRouter(engine, config)
    queue = Path(str(engine.path) + ".whatsapp.sqlite")

    def connect() -> sqlite3.Connection:
        db = sqlite3.connect(queue, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    with closing(connect()) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(
            """CREATE TABLE IF NOT EXISTS incoming(
                event TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT,
                attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0,
                last_error TEXT, completed INTEGER NOT NULL DEFAULT 0)"""
        )

    def dispatch(item: WhatsApp) -> None:
        lead = normalize(item)
        with read_transaction(engine.path) as db:
            prior, conflicts = repo.lookup(db, lead)
            conv = None
            if prior and not conflicts:
                row = db.execute(
                    "SELECT * FROM conversations WHERE lead_id=? ORDER BY (channel='whatsapp') DESC, id DESC LIMIT 1",
                    (prior["id"],),
                ).fetchone()
                conv = dict(row) if row is not None else None

        in_reply_flow = bool(
            prior
            and not conflicts
            and not prior["opted_out"]
            and conv is not None
            and (
                conv["state"] in ("AWAITING_SLOT", "AWAITING_ALTERNATIVE", "BOOKED")
                or conv.get("active_booking_id") is not None
                or prior["status"] in ("Invited", "Time requested")
            )
        )
        if in_reply_flow and prior is not None and conv is not None:
            category = classify_reply(item.text, pending_response_type=conv.get("pending_response_type"))
            if category != "QUALIFICATION_UPDATE":
                engine.transact(
                    f"wa-reply:{item.mid}",
                    lambda db: _handle_reply(db, action_router, prior, item),
                )
                return

        engine.ingest(item)

    def process_one() -> bool:
        with closing(connect()) as db:
            row = db.execute(
                "SELECT * FROM incoming WHERE completed=0 AND next_attempt<=? ORDER BY rowid LIMIT 1",
                (time.time(),),
            ).fetchone()
        if row is None:
            return False
        try:
            item = WhatsApp.model_validate_json(row["payload"])
            dispatch(item)
        except Exception:
            with closing(connect()) as db, db:
                attempts = row["attempts"] + 1
                db.execute(
                    "UPDATE incoming SET attempts=?,next_attempt=?,last_error=? WHERE event=?",
                    (
                        attempts,
                        time.time() + min(300, 2 ** min(attempts, 8)),
                        "processing_failed",
                        row["event"],
                    ),
                )
        else:
            with closing(connect()) as db, db:
                db.execute(
                    "UPDATE incoming SET completed=1,payload=NULL,last_error=NULL WHERE event=?",
                    (row["event"],),
                )
        return True

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stop = asyncio.Event()

        async def worker() -> None:
            while not stop.is_set():
                try:
                    worked = await run_in_threadpool(process_one)
                except sqlite3.Error:
                    worked = False
                try:
                    await asyncio.wait_for(stop.wait(), timeout=0.2 if worked else 1.0)
                except asyncio.TimeoutError:
                    pass

        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            stop.set()
            await task

    app = FastAPI(
        title="WhatsApp callback",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/webhooks/meta/whatsapp", response_class=PlainTextResponse)
    async def verify(request: Request):
        q = request.query_params
        supplied = q.get("hub.verify_token", "")
        challenge = q.get("hub.challenge", "")
        if (
            q.get("hub.mode") != "subscribe"
            or not challenge
            or not hmac.compare_digest(supplied.encode(), token.encode())
        ):
            raise HTTPException(403, "Verification failed.")
        return challenge

    @app.post("/webhooks/meta/whatsapp")
    async def receive(request: Request):
        size = 0
        chunks = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY:
                raise HTTPException(413, "Payload too large.")
            chunks.append(chunk)
        body = b"".join(chunks)
        signature = request.headers.get("x-hub-signature-256", "")
        expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature.encode(), expected.encode()):
            raise HTTPException(403, "Invalid signature.")

        try:
            data = json.loads(body)
            if not isinstance(data, dict) or data.get("object") != "whatsapp_business_account":
                raise ValueError()
            entries = data["entry"]
            if not isinstance(entries, list):
                raise ValueError()
            pending = []
            for entry in entries:
                if not isinstance(entry, dict):
                    raise ValueError()
                changes = entry.get("changes", [])
                if not isinstance(changes, list):
                    raise ValueError()
                for change in changes:
                    if not isinstance(change, dict):
                        raise ValueError()
                    if change.get("field") != "messages":
                        continue
                    value = change.get("value")
                    if not isinstance(value, dict):
                        raise ValueError()
                    metadata = value.get("metadata", {})
                    if not isinstance(metadata, dict) or metadata.get("phone_number_id") != phone_number_id:
                        raise ValueError()
                    messages = value.get("messages")
                    if messages is None:
                        # Status/read receipt webhooks carry "statuses" with no "messages".
                        continue
                    if not isinstance(messages, list):
                        raise ValueError()
                    contact_names = _extract_contact_names(value)
                    for msg in messages:
                        if not isinstance(msg, dict):
                            raise ValueError()
                        if msg.get("type") != "text":
                            continue
                        text_obj = msg.get("text")
                        if not isinstance(text_obj, dict) or not isinstance(text_obj.get("body"), str):
                            continue
                        body_text = text_obj["body"]
                        if not screen_text(body_text):
                            continue
                        sender_raw = msg.get("from")
                        wamid = msg.get("id")
                        if not isinstance(sender_raw, str) or not sender_raw or not isinstance(wamid, str) or not wamid:
                            raise ValueError()
                        normalized_phone = mobile("+" + sender_raw.lstrip("+"))
                        event_id = hashlib.sha256((phone_number_id + ":" + wamid).encode()).hexdigest()
                        timestamp = _parse_timestamp(msg.get("timestamp"))
                        item = WhatsApp(
                            mid=event_id,
                            sender=Contact(phone=normalized_phone, name=contact_names.get(sender_raw)),
                            text=body_text,
                            timestamp=timestamp,
                        )
                        payload = item.model_dump_json()
                        fingerprint = hashlib.sha256(payload.encode()).hexdigest()
                        pending.append((event_id, fingerprint, payload))

            with closing(connect()) as db, db:
                for event_id, fingerprint, payload in pending:
                    row = db.execute("SELECT fingerprint FROM incoming WHERE event=?", (event_id,)).fetchone()
                    if row and row["fingerprint"] != fingerprint:
                        raise ValueError()
                    db.execute(
                        "INSERT OR IGNORE INTO incoming(event,fingerprint,payload) VALUES(?,?,?)",
                        (event_id, fingerprint, payload),
                    )
        except (KeyError, TypeError, ValueError, OverflowError):
            raise HTTPException(400, "Invalid webhook payload.") from None
        except sqlite3.Error:
            raise HTTPException(503, "Queue unavailable.") from None
        return {"status": "accepted"}

    return app
