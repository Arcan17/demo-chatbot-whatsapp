"""Parseo del Markdown del negocio (FAQ + configuracion de agendamiento)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Faq:
    question: str
    answer: str


@dataclass
class BookingConfig:
    enabled: bool = False
    type_label: str = "tipo"
    type_options: list[str] = field(default_factory=list)
    slots: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    request_kind: str = "hora"
    start_message: str = ""


@dataclass
class Business:
    name: str
    notice: str = ""
    short_notice: str = ""
    city: str = ""
    booking: BookingConfig = field(default_factory=BookingConfig)
    faqs: list[Faq] = field(default_factory=list)


def _split(value: str, sep: str) -> list[str]:
    return [p.strip() for p in value.split(sep) if p.strip()]


def parse_business(text: str) -> Business:
    name = ""
    notice_lines: list[str] = []
    meta: dict[str, str] = {}
    booking_raw: dict[str, str] = {}
    faqs: list[Faq] = []
    section = "head"
    q: str | None = None
    ans: list[str] = []

    def flush() -> None:
        nonlocal q, ans
        if q and " ".join(ans).strip():
            faqs.append(Faq(q, "\n".join(ans).strip()))
        q, ans = None, []

    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if s.startswith("# ") and not name:
            name = s[2:].strip()
            continue
        if s.startswith("## "):
            flush()
            title = s[3:].strip().lower()
            section = "booking" if title.startswith("agendamiento") else (
                "faq" if title.startswith("preguntas") else "other")
            continue
        if section == "head":
            if s.startswith(">"):
                notice_lines.append(s.lstrip("> ").strip())
            elif ":" in s and not s.startswith("#"):
                k, _, v = s.partition(":")
                meta[k.strip().lower()] = v.strip()
        elif section == "booking":
            if s.startswith("- ") and ":" in s:
                k, _, v = s[2:].partition(":")
                booking_raw[k.strip().lower()] = v.strip()
        elif section == "faq":
            if s.startswith("### "):
                flush()
                q = s[4:].strip()
            elif q is not None and s:
                ans.append(s)
    flush()

    if not name:
        raise ValueError("El Markdown debe empezar con '# Nombre del negocio'")

    booking = BookingConfig(
        enabled=booking_raw.get("habilitado", "no").lower() in {"si", "sí", "true", "1", "yes"},
        type_label=booking_raw.get("etiqueta_tipo", "tipo"),
        type_options=_split(booking_raw.get("opciones_tipo", ""), "|"),
        slots=_split(booking_raw.get("franjas", ""), "|"),
        keywords=[k.lower() for k in _split(booking_raw.get("palabras_clave", ""), ",")],
        request_kind=booking_raw.get("tipo_solicitud", "hora"),
        start_message=booking_raw.get("mensaje_inicio", ""),
    )
    return Business(
        name=name,
        notice=" ".join(notice_lines).strip(),
        short_notice=meta.get("aviso_corto", ""),
        city=meta.get("ciudad", ""),
        booking=booking,
        faqs=faqs,
    )


def load_business(path: Path | str) -> Business:
    return parse_business(Path(path).read_text(encoding="utf-8"))
