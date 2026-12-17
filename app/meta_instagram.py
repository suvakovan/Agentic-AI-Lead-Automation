"""Dedicated local receiver for signed Meta Instagram messaging callbacks."""
import asyncio
import hashlib
import hmac
import json
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import Field, SecretStr, model_validator
from starlette.concurrency import run_in_threadpool

from app.adapters import _contacts, normalize
from app.config import Settings, load_settings
from app.schema import Instagram, Lead, Sender
from app.schemas.intake import Provided, Short
from app.services.bootstrap import build_engine
from app.utils.normalization import clean_text

MAX_BODY = 1024 * 1024


class MetaSender(Sender):
    scoped_id: Short


class MetaInstagram(Instagram):
    sender: MetaSender

    @model_validator(mode="after")
    def check_format(self):
        return self


@normalize.register
def normalize_meta(item: MetaInstagram) -> Lead:
    text = clean_text(item.text)
    return Lead(key=item.mid, source="instagram", instagram_scoped_id=item.sender.scoped_id,
                message_type="direct_message", original_text=item.text, text=text,
                provided=Provided(), source_timestamp=item.timestamp, metadata=None,
                **_contacts(item.sender, text))


def create(settings: Settings | None = None) -> FastAPI:
    config = settings or load_settings()
    token = config.meta_verify_token.get_secret_value()
    secret = config.meta_app_secret.get_secret_value()
    account = config.meta_instagram_account_id
    if not token.strip() or not secret.strip() or not account.strip():
        raise RuntimeError("Configure META_VERIFY_TOKEN, META_APP_SECRET and META_INSTAGRAM_ACCOUNT_ID.")
    engine = build_engine(config)
    queue = Path(str(engine.path) + ".meta.sqlite")

    def connect():
        db = sqlite3.connect(queue, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    with closing(connect()) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS incoming(
            event TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT,
            attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0,
            last_error TEXT, completed INTEGER NOT NULL DEFAULT 0)""")

    def process_one():
        import time
        with closing(connect()) as db:
            row = db.execute("SELECT * FROM incoming WHERE completed=0 AND next_attempt<=? "
                             "ORDER BY rowid LIMIT 1", (time.time(),)).fetchone()
        if row is None:
            return False
        try:
            engine.ingest(MetaInstagram.model_validate_json(row["payload"]))
        except Exception:
            with closing(connect()) as db, db:
                attempts = row["attempts"] + 1
                db.execute("UPDATE incoming SET attempts=?,next_attempt=?,last_error=? WHERE event=?",
                           (attempts, time.time() + min(300, 2 ** min(attempts, 8)),
                            "processing_failed", row["event"]))
        else:
            with closing(connect()) as db, db:
                db.execute("UPDATE incoming SET completed=1,payload=NULL,last_error=NULL WHERE event=?",
                           (row["event"],))
        return True

    @asynccontextmanager
    async def lifespan(app):
        stop = asyncio.Event()
        async def worker():
            while not stop.is_set():
                try:
                    worked = await run_in_threadpool(process_one)
                except sqlite3.Error:
                    worked = False
                try:
                    await asyncio.wait_for(stop.wait(), timeout=.2 if worked else 1)
                except asyncio.TimeoutError:
                    pass
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            stop.set()
            await task

    app = FastAPI(title="Instagram callback", lifespan=lifespan, docs_url=None,
                  redoc_url=None, openapi_url=None)

    @app.get("/webhooks/meta/instagram", response_class=PlainTextResponse)
    async def verify(request: Request):
        q = request.query_params
        supplied = q.get("hub.verify_token", "")
        challenge = q.get("hub.challenge", "")
        if (q.get("hub.mode") != "subscribe" or not challenge
                or not hmac.compare_digest(supplied.encode(), token.encode())):
            raise HTTPException(403, "Verification failed.")
        return challenge

    @app.post("/webhooks/meta/instagram")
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
            if not isinstance(data, dict) or data.get("object") != "instagram":
                raise ValueError()
            entries = data["entry"]
            if not isinstance(entries, list):
                raise ValueError()
            pending = []
            for entry in entries:
                if not isinstance(entry, dict) or entry.get("id") != account:
                    raise ValueError()
                events = entry.get("messaging", [])
                if not isinstance(events, list):
                    raise ValueError()
                for event in events:
                    message = event.get("message", {})
                    if not isinstance(message, dict):
                        raise ValueError()
                    if message.get("is_echo") or message.get("is_deleted") or message.get("is_unsupported"):
                        continue
                    if "text" not in message:
                        continue
                    sender = event["sender"]["id"]
                    if not isinstance(sender, str) or not sender or not isinstance(message["mid"], str):
                        raise ValueError()
                    if event.get("recipient", {}).get("id") != account:
                        raise ValueError()
                    scoped = hashlib.sha256((account + ":" + sender).encode()).hexdigest()
                    event_id = hashlib.sha256((account + ":" + message["mid"]).encode()).hexdigest()
                    stamp = event.get("timestamp")
                    timestamp = datetime.fromtimestamp(stamp / 1000, timezone.utc) if type(stamp) is int else None
                    item = MetaInstagram(mid=event_id, sender=MetaSender(scoped_id=scoped),
                                         text=message["text"], timestamp=timestamp)
                    payload = item.model_dump_json()
                    fingerprint = hashlib.sha256(payload.encode()).hexdigest()
                    pending.append((event_id, fingerprint, payload))
            with closing(connect()) as db, db:
                for event_id, fingerprint, payload in pending:
                    row = db.execute("SELECT fingerprint FROM incoming WHERE event=?", (event_id,)).fetchone()
                    if row and row["fingerprint"] != fingerprint:
                        raise ValueError()
                    db.execute("INSERT OR IGNORE INTO incoming(event,fingerprint,payload) VALUES(?,?,?)",
                               (event_id, fingerprint, payload))
        except (KeyError, TypeError, ValueError, OverflowError):
            raise HTTPException(400, "Invalid webhook payload.") from None
        except sqlite3.Error:
            raise HTTPException(503, "Queue unavailable.") from None
        return {"status": "accepted"}

    return app
