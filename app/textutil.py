"""Normalizacion de texto compartida (acentos, mayusculas, signos)."""
from __future__ import annotations

import re
import unicodedata


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9$%/:+\- ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def stem_token(tok: str) -> str:
    return tok[:-1] if len(tok) > 3 and tok.endswith("s") else tok


def stem_text(text: str) -> str:
    return " ".join(stem_token(t) for t in normalize(text).split())
