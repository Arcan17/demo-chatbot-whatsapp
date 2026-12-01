"""Verificacion del webhook, parseo de payloads Cloud API y envio (o log)."""
from __future__ import annotations

import hmac
import logging

import httpx

from . import config

log = logging.getLogger(__name__)


def verify_subscription(mode: str | None, token: str | None, challenge: str | None) -> str | None:
    if mode == "subscribe" and token and hmac.compare_digest(token, config.whatsapp_verify_token()):
        return challenge or ""
    return None


def verify_signature(raw: bytes, header: str | None, secret: str) -> bool:
    """Valida X-Hub-Signature-256 (HMAC-SHA256 del cuerpo crudo con el App Secret de Meta)."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw, "sha256").hexdigest()
    return hmac.compare_digest(header[len("sha256="):], expected)


def parse_inbound(payload: dict) -> list[dict]:
    """Extrae mensajes de texto; ignora statuses y otros tipos."""
    out: list[dict] = []
    for entry in (payload or {}).get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            pnid = (value.get("metadata") or {}).get("phone_number_id")
            names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts", []) or []}
            for msg in value.get("messages", []) or []:
                if msg.get("type") != "text":
                    continue
                body = ((msg.get("text") or {}).get("body") or "").strip()
                sender = msg.get("from")
                if not body or not sender:
                    continue
                out.append({"from": sender, "text": body[:4000], "phone_number_id": pnid,
                            "name": names.get(sender), "id": msg.get("id")})
    return out


def send_text(to: str, text: str) -> dict:
    token, pnid = config.whatsapp_access_token(), config.whatsapp_phone_number_id()
    if not token or not pnid:
        log.info("[whatsapp:sin credenciales] respuesta para %s: %s", to, text)
        return {"sent": False, "reason": "no_credentials"}
    url = f"{config.whatsapp_api_base()}/{config.whatsapp_api_version()}/{pnid}/messages"
    try:
        r = httpx.post(url, headers={"Authorization": f"Bearer {token}"}, timeout=10,
                       json={"messaging_product": "whatsapp", "to": to, "type": "text",
                             "text": {"body": text[:4000]}})
        r.raise_for_status()
        return {"sent": True}
    except Exception:  # noqa: BLE001
        log.warning("Fallo el envio a Graph API", exc_info=True)
        return {"sent": False, "reason": "error"}
