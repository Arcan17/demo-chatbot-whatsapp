"""ChatEngine: saludo, FAQ (RAG), agendamiento por pasos, derivacion a humano."""
from __future__ import annotations

import logging
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, rag
from .data_loader import Business
from .models import Appointment, ConversationState, Handoff, Message
from .rag import TfidfRetriever
from .textutil import normalize

log = logging.getLogger(__name__)

GREETINGS = {"hola", "holi", "buenas", "buenos", "buen", "hey", "ola", "saludos"}
CANCEL = {"cancelar", "cancela", "olvidalo", "salir", "mejor no", "cancelalo", "no quiero seguir"}
BACK_TO_BOT = {"volver al bot", "volver con el bot", "seguir con el bot"}
HOWTO = re.compile(r"\b(como|de que forma|que pasos|donde)\b")
HANDOFF_PHRASES = re.compile(
    r"\b(hablar con (una |un )?(persona|humano|alguien|ejecutivo|recepcionista|asesor|operador)"
    r"|(ejecutivo|recepcionista|asesor|operador|humano)"
    r"|pasame con alguien|pasame con una persona|persona real)\b"
)
HANDOFF_EXPLICIT = re.compile(
    r"\b(hablar con (una |un )?(persona|humano|alguien|ejecutivo|recepcionista|asesor|operador)"
    r"|pasame con alguien|pasame con una persona|persona real)\b"
)
COMPLAINT = re.compile(r"\b(reclamo|queja|esto no sirve|pesimo|pesima|estafa|terrible servicio|no me sirve)\b")
BOOKING_STATES = {"booking_name", "booking_type", "booking_slot"}


def _word_in(phrase: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def _pick(options: list[str], text: str) -> str | None:
    t = normalize(text)
    if not t:
        return None
    if t.isdigit():
        i = int(t)
        return options[i - 1] if 1 <= i <= len(options) else None
    keys = [normalize(o.split("(")[0]) for o in options]
    for i, k in enumerate(keys):
        if k == t:
            return options[i]
    if len(t) >= 3:
        for i, k in enumerate(keys):
            if k.startswith(t):
                return options[i]
        for i, k in enumerate(keys):
            if t in k or k in t:
                return options[i]
    return None


def _numbered(options: list[str]) -> str:
    return "\n".join(f"{i}. {o}" for i, o in enumerate(options, 1))


class ChatEngine:
    def __init__(self, business: Business, retriever: TfidfRetriever):
        self.business = business
        self.retriever = retriever

    # ---- helpers -------------------------------------------------------
    @property
    def _kind(self) -> str:
        return self.business.booking.request_kind

    def _state(self, db: Session, key: str) -> ConversationState:
        st = db.get(ConversationState, key)
        if st is None:
            st = ConversationState(session_key=key, state="idle", greeted=0, misses=0)
            db.add(st)
            db.flush()
        return st

    def _save(self, db: Session, key: str, role: str, content: str) -> None:
        db.add(Message(session_key=key, role=role, content=content))

    def _reset_booking(self, st: ConversationState) -> None:
        st.state = "idle"
        st.customer_name = st.booking_type = st.preferred_slot = None

    def _handoff(self, db, st, key, source, phone, reason, text) -> tuple[str, int]:
        h = Handoff(session_key=key, source=source, phone=phone, reason=reason,
                    trigger_message=text, status="pending")
        db.add(h)
        db.flush()
        self._reset_booking(st)
        st.state = "handoff_pending"
        reply = (f"Listo, te derivo con una persona del equipo de {self.business.name} (ejemplo). "
                 "En un caso real te contactarían por este mismo medio. Puedes seguir dejando un recado. "
                 "Si prefieres seguir con el bot, escribe «volver al bot».")
        return reply, h.id

    # ---- entrada -------------------------------------------------------
    def handle(self, db: Session, session_key: str, message: str, source: str = "web",
               phone: str | None = None) -> dict:
        st = self._state(db, session_key)
        self._save(db, session_key, "user", message)
        out = {"reply": "", "matches": [], "appointment_id": None, "handoff_id": None}
        norm = normalize(message)

        # Staff cerro el handoff -> el bot retoma.
        if st.state == "handoff_pending":
            last = db.scalars(select(Handoff).where(Handoff.session_key == session_key)
                              .order_by(Handoff.id.desc())).first()
            if last is not None and last.status == "closed":
                st.state = "idle"

        if st.state == "handoff_pending":
            if any(_word_in(p, norm) for p in BACK_TO_BOT):
                for h in db.scalars(select(Handoff).where(Handoff.session_key == session_key,
                                                          Handoff.status != "closed")):
                    h.status = "closed"
                st.state = "idle"
                out["reply"] = "Listo, vuelvo a atenderte yo. ¿En qué te ayudo?"
            else:
                out["reply"] = ("Quedó derivado a un integrante del equipo de ejemplo; en un caso real te "
                                "contactarían. Puedes seguir dejando un recado.")
        elif COMPLAINT.search(norm) or (HANDOFF_EXPLICIT if st.state in BOOKING_STATES else HANDOFF_PHRASES).search(norm):
            reason = "complaint" if COMPLAINT.search(norm) else "user_request"
            out["reply"], out["handoff_id"] = self._handoff(db, st, session_key, source, phone, reason, message)
        elif st.state in BOOKING_STATES:
            self._booking_step(db, st, session_key, source, phone, message, norm, out)
        else:
            self._idle(db, st, session_key, source, phone, message, norm, out)

        self._save(db, session_key, "assistant", out["reply"])
        db.flush()
        out["state"] = st.state
        return out

    # ---- idle ----------------------------------------------------------
    def _idle(self, db, st, key, source, phone, message, norm, out) -> None:
        b = self.business
        if any(_word_in(c, norm) for c in CANCEL):
            out["reply"] = "No hay nada en curso que cancelar. ¿En qué te ayudo?"
            return
        words = norm.split()
        if words and words[0] in GREETINGS and len(words) <= 4:
            st.misses = 0
            if st.greeted:
                out["reply"] = "¡Hola de nuevo! ¿En qué te ayudo?"
            else:
                st.greeted = 1
                out["reply"] = (
                    f"¡Hola! Soy el asistente virtual de {b.name}. {b.short_notice}\n\n"
                    f"Puedo responder preguntas frecuentes, dejar una solicitud de {self._kind} "
                    f"o derivarte con una persona. Prueba: «horario», «quiero una {self._kind}», "
                    "«hablar con una persona».")
            return
        if b.booking.enabled and not HOWTO.search(norm) and any(_word_in(k, norm) for k in b.booking.keywords):
            st.misses = 0
            st.state = "booking_name"
            out["reply"] = f"{b.booking.start_message} ¿Cuál es tu nombre?".strip()
            return
        matches = self.retriever.search(message)
        out["matches"] = [{"question": m.faq.question, "score": round(m.score, 3)} for m in matches]
        best = self.retriever.best(message)
        if best is not None:
            st.misses = 0
            text = None
            if config.openai_api_key():
                text = rag.generate_with_llm(message, matches, b.name)
            out["reply"] = text or rag.format_faq_answer(best)
            return
        st.misses = (st.misses or 0) + 1
        if st.misses >= 2:
            st.misses = 0
            out["reply"], out["handoff_id"] = self._handoff(db, st, key, source, phone, "low_confidence", message)
            return
        out["reply"] = (f"No tengo ese dato con certeza. Puedo dejar una solicitud de {self._kind} "
                        "(escribe «quiero una " + self._kind + "») o derivarte con una persona "
                        "(«hablar con una persona»).")

    # ---- agendamiento --------------------------------------------------
    def _booking_step(self, db, st, key, source, phone, message, norm, out) -> None:
        bk = self.business.booking
        if any(_word_in(c, norm) for c in CANCEL):
            self._reset_booking(st)
            out["reply"] = f"Listo, cancelé la solicitud de {self._kind}. No guardé nada. ¿Algo más?"
            return
        if st.state == "booking_name":
            name = message.strip()
            if len(name) < 2 or len(name) > 80 or not re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]", name):
                out["reply"] = "¿Me indicas tu nombre, por favor?"
                return
            st.customer_name = name
            st.state = "booking_type"
            out["reply"] = (f"Gracias, {name}. ¿Qué {bk.type_label} necesitas? Responde con el número o el nombre:\n"
                            + _numbered(bk.type_options))
        elif st.state == "booking_type":
            choice = _pick(bk.type_options, message)
            if not choice:
                out["reply"] = f"No reconocí esa opción. Elige un {bk.type_label}:\n" + _numbered(bk.type_options)
                return
            st.booking_type = choice
            st.state = "booking_slot"
            out["reply"] = f"Perfecto: {choice}. ¿Qué franja prefieres?\n" + _numbered(bk.slots)
        elif st.state == "booking_slot":
            choice = _pick(bk.slots, message)
            if not choice:
                out["reply"] = "No reconocí esa franja. Elige una:\n" + _numbered(bk.slots)
                return
            appt = Appointment(source=source, session_key=key, phone=phone,
                               customer_name=st.customer_name or "", booking_type=st.booking_type or "",
                               preferred_slot=choice, status="solicitada")
            db.add(appt)
            db.flush()
            out["appointment_id"] = appt.id
            out["reply"] = (f"Quedó registrada tu SOLICITUD de {self._kind} (N.º {appt.id}):\n"
                            f"• Nombre: {appt.customer_name}\n• {bk.type_label.capitalize()}: {appt.booking_type}\n"
                            f"• Franja: {choice}\n\nNo es una reserva confirmada: en un caso real, "
                            "el equipo te contactaría para confirmarla.")
            self._reset_booking(st)
