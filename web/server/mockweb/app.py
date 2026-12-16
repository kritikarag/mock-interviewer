"""The Mock Interviewer website: a small FastAPI server around the Python core.

Settings (environment variables):
  MI_ACCESS_CODE   the invite code friends type to sign in (required)
  MI_SECRET        signs the sign-in cookie (required; any long random string)
  MI_DATA_DIR      where each person's interviews are kept (default ./data)
  MI_MONTHLY_LIMIT questions each person may generate per month (default 30, 0 = no limit)
  plus the model settings in llm.py
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .hub import Hub, LimitReached
from .llm import check_config

STATIC = Path(__file__).parent / "static"
COOKIE = "mi_session"
COOKIE_DAYS = 30


def _secret() -> bytes:
    s = os.environ.get("MI_SECRET", "")
    if len(s) < 16:
        raise RuntimeError("Set MI_SECRET to a long random string (16+ characters).")
    return s.encode()


def sign(user: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"u": user, "t": int(time.time())}).encode()).decode()
    mac = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{mac}"


def verify(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    body, mac = token.rsplit(".", 1)
    if not hmac.compare_digest(mac, hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
    except ValueError:
        return None
    if time.time() - data.get("t", 0) > COOKIE_DAYS * 86400:
        return None
    return data.get("u")


def user_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:40]


def create_app() -> FastAPI:
    _secret()  # fail at start-up, not at the first sign-in
    if not os.environ.get("MI_ACCESS_CODE"):
        raise RuntimeError("Set MI_ACCESS_CODE: the invite code your friends will type to sign in.")
    data_root = Path(os.environ.get("MI_DATA_DIR", "data")).resolve() / "users"
    data_root.mkdir(parents=True, exist_ok=True)
    limit = int(os.environ.get("MI_MONTHLY_LIMIT", "30"))
    hubs: dict[str, Hub] = {}

    def hub_for(user: str) -> Hub:
        if user not in hubs:
            hubs[user] = Hub(user, data_root, limit)
        return hubs[user]

    app = FastAPI(title="Mock Interviewer", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/me")
    def me(request: Request):
        user = verify(request.cookies.get(COOKIE))
        return {"user": user, "modelProblem": check_config()}

    @app.post("/api/login")
    async def login(request: Request):
        body = await request.json()
        name, code = str(body.get("name", "")), str(body.get("code", ""))
        if not hmac.compare_digest(code.strip(), os.environ["MI_ACCESS_CODE"]):
            await asyncio.sleep(1)  # slow down guessing
            return JSONResponse({"error": "That invite code isn't right."}, status_code=401)
        user = user_slug(name)
        if not user:
            return JSONResponse({"error": "Type your name."}, status_code=400)
        resp = JSONResponse({"user": user})
        resp.set_cookie(COOKIE, sign(user), max_age=COOKIE_DAYS * 86400, httponly=True, samesite="lax",
                        secure=os.environ.get("MI_SECURE_COOKIE", "1") == "1")
        return resp

    @app.post("/api/logout")
    def logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE)
        return resp

    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.websocket("/api/ws")
    async def ws(socket: WebSocket):
        user = verify(socket.cookies.get(COOKIE))
        if not user:
            await socket.close(code=4401)
            return
        await socket.accept()
        hub = hub_for(user)
        hub.loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        hub.queues.add(queue)

        async def pump():
            while True:
                await socket.send_json(await queue.get())

        async def run(msg: dict):
            rid = msg.get("id")
            try:
                result = await asyncio.to_thread(hub.handle, str(msg.get("method", "")), msg.get("params") or {})
                out = {"id": rid, "result": result}
            except LimitReached as e:
                out = {"id": rid, "error": str(e), "code": "limit"}
            except Exception as e:  # every failure goes back to the page as a readable message
                out = {"id": rid, "error": str(e) or type(e).__name__}
            await queue.put(out)

        sender = asyncio.create_task(pump())
        tasks: set[asyncio.Task] = set()
        try:
            while True:
                msg = await socket.receive_json()
                t = asyncio.create_task(run(msg))
                tasks.add(t)
                t.add_done_callback(tasks.discard)
        except WebSocketDisconnect:
            pass
        finally:
            hub.queues.discard(queue)
            sender.cancel()

    if STATIC.exists():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

        @app.get("/{path:path}")
        def index(path: str):
            return FileResponse(STATIC / "index.html")

    return app
