from __future__ import annotations

import hmac
import json
import logging
import uuid
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, db, whatsapp
from .data_loader import load_business
from .engine import ChatEngine
from .models import Appointment, Handoff, Message
from .rag import TfidfRetriever
from .security import LoginLimiter, RateLimiter, SessionStore, client_ip, is_https

log = logging.getLogger("app")
CL = ZoneInfo("America/Santiago")
COOKIE = "inbox_auth"


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message vacío")
        return v


class StatusIn(BaseModel):
    status: str = Field(pattern="^(taken|closed)$")


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.reset_engine()
        db.init_db()
        business = load_business(config.faq_path())
        app.state.business = business
        app.state.engine = ChatEngine(business, TfidfRetriever(business.faqs))
        log.info("Demo lista: %s (%s)", business.name, config.dataset_name())
        yield

    app = FastAPI(title="Demo chatbot WhatsApp (datos ficticios)", lifespan=lifespan)
    base = config.BASE_DIR
    app.mount("/static", StaticFiles(directory=base / "static"), name="static")
    templates = Jinja2Templates(directory=base / "templates")

    def fmt(dt):
        return dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(CL).strftime("%d-%m-%Y %H:%M") if dt else ""

    templates.env.filters["cl"] = fmt

    login_limiter, sessions = LoginLimiter(), SessionStore()
    chat_limiter = RateLimiter(config.int_env("RATE_LIMIT_PER_MINUTE", 60))

    def require_inbox(request: Request) -> None:
        pw = config.inbox_password()
        if not pw:
            raise HTTPException(401, "Bandeja bloqueada: define INBOX_PASSWORD")
        supplied = request.headers.get("x-inbox-password") or ""
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            supplied = auth[7:]
        ip = client_ip(request)
        if login_limiter.blocked(ip):
            raise HTTPException(429, "Demasiados intentos; espera unos minutos")
        if sessions.valid(request.cookies.get(COOKIE)):
            return
        if supplied and hmac.compare_digest(supplied, pw):
            return
        if supplied:
            login_limiter.fail(ip)
        raise HTTPException(401, "No autorizado")

    # ---- publico -------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(request, "index.html", {
            "b": app.state.business, "dataset": config.dataset_name()})

    @app.get("/health")
    def health():
        b = app.state.business
        return {"ok": True, "business": b.name, "dataset": config.dataset_name(),
                "faq_count": len(b.faqs), "llm_enabled": bool(config.openai_api_key())}

    @app.get("/api/info")
    def info():
        b = app.state.business
        bk = b.booking
        return {"business": b.name, "city": b.city, "fiction_notice": b.notice, "short_notice": b.short_notice,
                "dataset": config.dataset_name(),
                "booking": {"enabled": bk.enabled, "type_label": bk.type_label, "type_options": bk.type_options,
                            "slots": bk.slots, "request_kind": bk.request_kind}}

    def _chat(db_: Session, key: str, text: str, source: str, phone: str | None = None) -> dict:
        return app.state.engine.handle(db_, key, text, source=source, phone=phone)

    @app.post("/chat")
    def chat(body: ChatIn, request: Request, db_: Session = Depends(db.get_db)):
        if not chat_limiter.hit(client_ip(request)):
            raise HTTPException(429, "Demasiadas solicitudes; intenta en un minuto")
        sid = body.session_id or str(uuid.uuid4())
        res = _chat(db_, sid, body.message, "web")
        b = app.state.business
        return {"reply": res["reply"], "session_id": sid, "source": "web", "matches": res["matches"],
                "appointment_id": res["appointment_id"], "handoff_id": res["handoff_id"],
                "state": res["state"], "business": b.name, "fiction_notice": b.notice}

    # ---- WhatsApp ------------------------------------------------------
    @app.get("/webhook/whatsapp")
    def wa_verify(request: Request):
        q = request.query_params
        ch = whatsapp.verify_subscription(q.get("hub.mode"), q.get("hub.verify_token"), q.get("hub.challenge"))
        if ch is None:
            raise HTTPException(403, "Token de verificación inválido")
        return PlainTextResponse(ch)

    @app.post("/webhook/whatsapp")
    async def wa_inbound(request: Request, db_: Session = Depends(db.get_db)):
        raw = await request.body()
        if config.whatsapp_app_secret() and not whatsapp.verify_signature(
                raw, request.headers.get("x-hub-signature-256"), config.whatsapp_app_secret()):
            raise HTTPException(403, "Firma inválida")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise HTTPException(400, "JSON inválido")
        if not isinstance(payload, dict):
            raise HTTPException(400, "JSON inválido")
        for m in whatsapp.parse_inbound(payload):
            try:
                res = _chat(db_, f"wa:{m['from']}", m["text"], "whatsapp", phone=m["from"])
                whatsapp.send_text(m["from"], res["reply"])
            except Exception:  # noqa: BLE001
                log.exception("Error procesando mensaje de WhatsApp")
        return {"status": "ok"}

    # ---- bandeja -------------------------------------------------------
    @app.post("/inbox/login")
    async def inbox_login(request: Request):
        form = await request.form()
        pw = config.inbox_password()
        ip = client_ip(request)
        ctx = {"b": app.state.business, "login": True, "error": True}
        if login_limiter.blocked(ip):
            return templates.TemplateResponse(request, "inbox.html", {**ctx, "blocked": True}, status_code=429)
        if not pw or not hmac.compare_digest(str(form.get("password", "")), pw):
            login_limiter.fail(ip)
            return templates.TemplateResponse(request, "inbox.html", ctx, status_code=401)
        login_limiter.reset(ip)
        r = RedirectResponse("/inbox", status_code=303)
        r.set_cookie(COOKIE, sessions.create(), httponly=True, samesite="strict", secure=is_https(request), max_age=8 * 3600)
        return r

    @app.get("/inbox", response_class=HTMLResponse)
    def inbox(request: Request, db_: Session = Depends(db.get_db)):
        try:
            require_inbox(request)
        except HTTPException as e:
            return templates.TemplateResponse(request, "inbox.html", {
                "b": app.state.business, "login": True, "error": False,
                "locked": not config.inbox_password()}, status_code=e.status_code)
        appts = db_.scalars(select(Appointment).order_by(Appointment.id.desc()).limit(100)).all()
        handoffs = db_.scalars(select(Handoff).order_by(Handoff.id.desc()).limit(100)).all()
        threads = {}
        for h in handoffs:
            msgs = db_.scalars(select(Message).where(Message.session_key == h.session_key)
                               .order_by(Message.id.desc()).limit(6)).all()
            threads[h.id] = list(reversed(msgs))
        return templates.TemplateResponse(request, "inbox.html", {
            "b": app.state.business, "login": False, "appts": appts, "handoffs": handoffs, "threads": threads})

    @app.post("/inbox/handoffs/{hid}/status", dependencies=[Depends(require_inbox)])
    def handoff_status(hid: int, body: StatusIn, db_: Session = Depends(db.get_db)):
        h = db_.get(Handoff, hid)
        if h is None:
            raise HTTPException(404, "Handoff no existe")
        h.status = body.status
        return {"id": h.id, "status": h.status}

    @app.get("/api/appointments", dependencies=[Depends(require_inbox)])
    def appointments(db_: Session = Depends(db.get_db)):
        rows = db_.scalars(select(Appointment).order_by(Appointment.id.desc()).limit(100)).all()
        return [{"id": a.id, "source": a.source, "customer_name": a.customer_name,
                 "booking_type": a.booking_type, "preferred_slot": a.preferred_slot,
                 "status": a.status, "phone": a.phone, "created_at": a.created_at.isoformat()} for a in rows]

    return app


app = create_app()
