import hashlib
import json
import os
import re
import secrets
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import service as s
from .intake import report
from .kipps import Kipps, digits


@asynccontextmanager
async def lifespan(app):
    s.init()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(s.Rejected)
def error(req, err):
    return JSONResponse({"detail": str(err)}, status_code=403)


def token(req):
    return req.headers.get("Authorization", "").removeprefix("Bearer ")


def actor(req):
    if s.DEMO:
        return req.query_params.get("actor", "admin")
    for k, v in json.loads(os.getenv("DASHBOARD_TOKENS", "{}")).items():
        if len(v) >= 32 and secrets.compare_digest(token(req), v):
            return k
    raise HTTPException(401, "Sign in with a dashboard token")


def check(req, key):
    expected = os.getenv(key, "")
    if s.DEMO or len(expected) < 32 or not secrets.compare_digest(token(req), expected):
        raise HTTPException(403)


@app.get("/api/state")
def state(request: Request):
    return s.view(actor(request))


@app.post("/api/action")
def dashboard(request: Request, body: dict):
    who = actor(request)
    s.require(body.get("action") != "delivered")
    if not s.DEMO:
        s.require(
            body.get("action")
            in ("assign", "resolve", "accept", "decline", "start", "complete")
        )
    if body.get("action") == "report":
        return report(who, body)
    result = s.run(who, body)
    if s.DEMO:
        s.drain()
    return {"id": result["id"]}


@app.post("/api/reset")
def reset(request: Request, body: dict):
    s.require(
        s.DEMO and actor(request) == "admin" and body.get("confirm") == "reset demo"
    )
    s.init(reset=True)
    return {"ok": True}


@app.post("/api/kipps")
def agent(request: Request, body: dict):
    check(request, "INBOUND_SECRET")
    # Only a trusted server mapping may supply the immutable session identity.
    phone = digits(str(body.get("sender", "")))
    s.require(
        re.fullmatch(r"[1-9]\d{9,14}", phone)
        and phone in os.getenv("TEST_NUMBERS", "").split(","),
        "Sender not enabled",
    )
    op = body.get("action")
    s.require(
        op
        in (
            "context",
            "report",
            "create",
            "message",
            "choose",
            "reschedule",
            "human",
            "revisit",
            "cancel",
            "rate",
            "accept",
            "decline",
            "start",
            "complete",
        )
    )
    memory = {}
    if op in ("context", "report", "create"):
        try:
            api = Kipps(os.getenv("KIPPS_API_KEY"))
            try:
                contact = api.lookup(phone)
            finally:
                api.client.close()
            memory = (contact or {}).get("custom_fields") or {}
            if not isinstance(memory, dict):
                raise ValueError("Unexpected contact format")
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise HTTPException(
                503, "Contact lookup unavailable. Use Inbox for assistance."
            ) from exc
    with s.conn() as db:
        s.lock(db)
        person = db.execute("select * from people where phone=%s", (phone,)).fetchone()
        if not person:
            user = "user-" + hashlib.sha256(phone.encode()).hexdigest()[:18]
            db.execute(
                "insert into people(id,role,name,phone,language) values(%s,'customer',%s,%s,%s)",
                (
                    user,
                    "Customer " + phone[-4:],
                    phone,
                    memory.get("gs_language") or "English",
                ),
            )
        else:
            user = person["id"]
        if op == "context":
            pending = db.execute(
                "select data from pending_reports where actor=%s", (user,)
            ).fetchone()
            hold = s.held(db, user)
    if op == "context":
        rows = s.view(user)["cases"]
        return {
            "language": (person or {}).get("language")
            or memory.get("gs_language")
            or "English",
            "active_handoff": hold["id"] if hold else None,
            "pending_question": pending["data"]["messages"][-1]["text"]
            if pending
            else None,
            "requests": [
                {
                    k: c.get(k)
                    for k in (
                        "id",
                        "issue",
                        "trade",
                        "at",
                        "status",
                        "offer",
                        "fee",
                        "options",
                        "revisit",
                        "completed",
                        "hours",
                        "paused",
                        "reported",
                        "used",
                    )
                }
                for c in rows[:10]
            ],
        }
    if op == "report":
        return report(user, body)
    if op == "choose":
        s.require(type(body.get("at")) is int, "Confirm the quoted time")
    c = s.run(user, body)
    if person and person["role"] == "provider":
        # A decline removes the offer from this provider's view immediately.
        # Do not return the customer's next match or complaint to this actor.
        if op == "decline" or c["provider"] != user:
            return {"id": c["id"], "status": "Offer closed"}
        return {
            "id": c["id"],
            "status": c["status"],
            "confirmation_by_worker": op == "accept",
        }
    view = next(r for r in s.view(user)["cases"] if r["id"] == c["id"])
    return {
        **{
            k: view.get(k)
            for k in (
                "id",
                "language",
                "trade",
                "status",
                "at",
                "fee",
                "offer",
                "options",
                "expires",
                "hours",
                "completed",
                "revisit",
            )
        },
        "assign_human": c["paused"],
        "priority": c["priority"],
        "confirmation_by_worker": op == "accept",
    }


@app.post("/api/delivered")
def receipt(request: Request, body: dict):
    check(request, "RECEIPT_SECRET")
    c = s.run(body.get("provider"), {**body, "action": "delivered"})
    return {"expires": c["expires"]}


@app.get("/health")
def health():
    return {"demo": s.DEMO, "ready": True}


if (s.ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=s.ROOT / "web/dist", html=True), name="ui")
