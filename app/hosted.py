"""Single-worker assessment host. Only the health probe and Meta callback bypass login."""

from __future__ import annotations

import asyncio
import hmac
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
import secrets
import time
from urllib.parse import parse_qs

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
)
from starlette.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders

from app.config import ROOT, Settings, load_settings
from app.database.health import database_available
from app.main import create as make_api

COOKIE = "__Host-relay"
TTL = 4 * 3600
WA = "/webhooks/meta/whatsapp"
LOGIN = ROOT / "app" / "login.html"


def matches(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class Gateway:
    def __init__(self, config: Settings, password: str, dist: Path, *, public_demo: bool = False):
        self.public_demo = public_demo
        if len(password) < 24 or len(config.workflow_reviewer_token.get_secret_value()) < 24:
            raise RuntimeError("Set independent strong demo and staff secrets on the server.")
        if (
            config.mode != "offline"
            or config.allow_external_sends
            or config.email_enabled
            or (config.calendar_mode != "simulation" or config.delivery_mode != "simulation")
        ):
            raise RuntimeError("This demo requires offline extraction and simulated actions.")
        if not (dist / "index.html").is_file():
            raise RuntimeError("Build the frontend before starting the hosted demo.")
        self.password = password
        self.config = config
        self.staff = config.workflow_reviewer_token.get_secret_value()
        self.verify = config.whatsapp_verify_token.get_secret_value()
        if password == self.staff or self.verify in (password, self.staff):
            raise RuntimeError("Do not reuse secrets across services.")
        self.dist = dist
        self.files = StaticFiles(directory=dist)
        self.sessions: dict[str, float] = {}
        self.login = LOGIN.read_text("utf8")
        self.api = make_api(settings=config)
        self.whatsapp = None
        if config.whatsapp_enabled:
            from app.meta_whatsapp import create as make_receiver

            self.whatsapp = make_receiver(settings=config)

        @asynccontextmanager
        async def lifespan(_):
            async with AsyncExitStack() as stack:
                for instance in (self.api, self.whatsapp):
                    if instance is not None:
                        await stack.enter_async_context(instance.router.lifespan_context(instance))
                yield

        self.lifecycle = Starlette(lifespan=lifespan)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.lifecycle(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})

        async def secure(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["cache-control"] = "no-store"
                headers["referrer-policy"] = "no-referrer"
                headers["x-content-type-options"] = "nosniff"
                headers["x-frame-options"] = "DENY"
                headers["content-security-policy"] = (
                    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                    "font-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
                    "form-action 'self'; connect-src 'self'"
                )
            await send(message)

        req = Request(scope, receive)
        path, method = scope["path"], req.method

        async def reply(response):
            await response(scope, receive, secure)

        if path == "/healthz" and method in ("GET", "HEAD"):
            ok = await asyncio.to_thread(database_available, self.config.database_path)
            return await reply(
                JSONResponse({"status": "ok" if ok else "unavailable"}, 200 if ok else 503)
            )
        if path == WA and method in ("GET", "POST"):
            if self.whatsapp is not None:
                return await self.whatsapp(scope, receive, secure)
            # Allow Meta to verify the URL before a business phone is configured.
            # No unsigned, unconfigured or simulated event is treated as delivered.
            if method == "POST" or not self.verify:
                return await reply(PlainTextResponse("Receiver disabled", 503))
            q = req.query_params
            challenge = q.get("hub.challenge", "")
            if (
                q.getlist("hub.mode") == ["subscribe"]
                and challenge.isascii()
                and challenge.isdigit()
                and len(challenge) <= 128
                and len(q.getlist("hub.verify_token")) == 1
                and matches(q["hub.verify_token"], self.verify)
            ):
                return await reply(PlainTextResponse(challenge))
            return await reply(PlainTextResponse("Verification failed", 403))
        if method not in ("HEAD", "GET"):
            origin = req.headers.get("origin", "")
            host = req.headers.get("host", "")
            if (
                not host
                or origin != "https://" + host
                or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            ):
                return await reply(PlainTextResponse("Invalid origin", 403))
        sid = req.cookies.get(COOKIE, "")
        now = time.monotonic()
        if path == "/session/login" and method == "POST":
            if not req.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
                return await reply(PlainTextResponse("Form required", 415))
            raw = bytearray()
            async for chunk in req.stream():
                if len(raw) + len(chunk) > 1024:
                    return await reply(PlainTextResponse("Form too large", 413))
                raw.extend(chunk)
            value = parse_qs(raw.decode(errors="replace")).get("password", [""])[0]
            if not matches(value, self.password):
                await asyncio.sleep(0.4)
                return await reply(
                    HTMLResponse(
                        self.login.replace("<!--error-->", "Incorrect password. Try again."), 401
                    )
                )
            self.sessions = {s: t for s, t in self.sessions.items() if t > now and s != sid}
            if len(self.sessions) >= 64:
                del self.sessions[next(iter(self.sessions))]
            fresh = secrets.token_urlsafe(32)
            self.sessions[fresh] = now + TTL
            response = RedirectResponse("/", 303)
            response.set_cookie(
                COOKIE, fresh, max_age=TTL, httponly=True, secure=True, samesite="lax", path="/"
            )
            return await reply(response)
        if path == "/session/logout" and method == "POST":
            self.sessions.pop(sid, None)
            response = RedirectResponse("/", 303)
            response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax", path="/")
            return await reply(response)
        html = method in ("GET", "HEAD") and (
            path == "/" or "text/html" in req.headers.get("accept", "")
        )
        if not self.public_demo and self.sessions.get(sid, 0) <= now:
            if html:
                return await reply(HTMLResponse(self.login.replace("<!--error-->", "")))
            return await reply(JSONResponse({"detail": "Sign in to Relay AI."}, 401))
        if path.startswith("/assets/") or path == "/favicon.svg":
            return await self.files(scope, receive, secure)
        if html and not path.startswith(("/api/", "/webhooks/")):
            return await reply(FileResponse(self.dist / "index.html"))
        # The public assessment demo grants access to simulated operations only.
        # Private mode requires a verified session. Ignore client assertions.
        headers = [
            (k, v)
            for k, v in scope["headers"]
            if k.lower() not in (b"authorization", b"x-reviewer-role", b"x-reviewer-id", b"cookie")
        ]
        headers += [
            (b"authorization", b"Bearer " + self.staff.encode()),
            (b"x-reviewer-role", b"ADMIN"),
        ]
        authenticated = {**scope, "headers": headers, "relay.staff_session": True}
        return await self.api(authenticated, receive, secure)


def create():
    cfg = load_settings()
    db = Path(cfg.database_path)
    db.parent.mkdir(parents=True, exist_ok=True)
    if os.getenv("RELAY_SEED_DEMO") == "true" and not db.exists():
        from scripts.seed_demo import seed_demo

        seed_demo(str(db))
    return Gateway(cfg, os.environ["RELAY_DEMO_PASSWORD"], ROOT / "frontend" / "dist", public_demo=True)


if __name__ == "__main__":
    # A fresh Railway volume is usually owned by root. Grant only its own mount to the service.
    if hasattr(os, "getuid") and os.getuid() == 0:
        if os.getenv("DATABASE_PATH") != "/data/relay.db":
            raise RuntimeError("The container expects DATABASE_PATH=/data/relay.db.")
        Path("/data").mkdir(exist_ok=True)
        os.chown("/data", 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    uvicorn.run(
        create(),
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        access_log=False,
        proxy_headers=False,
        workers=1,
    )
