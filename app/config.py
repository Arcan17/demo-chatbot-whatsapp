"""Configuracion leida del entorno en el momento de usarse."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)

DATASET_FILES = {"clinica": "clinica_dental.md", "inmobiliaria": "inmobiliaria.md"}
DATASET_ALIASES = {
    "clinica": "clinica",
    "dental": "clinica",
    "clinica_dental": "clinica",
    "sonrisa": "clinica",
    "inmobiliaria": "inmobiliaria",
    "costa": "inmobiliaria",
    "realestate": "inmobiliaria",
}


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def data_dir() -> Path:
    raw = env("DATA_DIR")
    return Path(raw) if raw else BASE_DIR / "data"


def dataset_name() -> str:
    """Alias conocidos, o cualquier data/<nombre>.md (cliente nuevo = archivo nuevo)."""
    raw = env("DEMO_DATASET", "clinica").lower().replace("-", "_").replace(" ", "_")
    if raw in DATASET_ALIASES:
        return DATASET_ALIASES[raw]
    if (data_dir() / f"{raw}.md").exists():
        return raw
    return "clinica"


def faq_path() -> Path:
    raw = env("FAQ_PATH")
    if raw:
        return Path(raw)
    name = dataset_name()
    return data_dir() / DATASET_FILES.get(name, f"{name}.md")


def database_url() -> str:
    url = env("DATABASE_URL")
    if not url:
        return f"sqlite:///{data_dir() / 'app.db'}"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def openai_api_key() -> str:
    return env("OPENAI_API_KEY")


def openai_model() -> str:
    return env("OPENAI_MODEL", "gpt-4o-mini")


def rag_threshold() -> float:
    try:
        return float(env("RAG_THRESHOLD", "0.12"))
    except ValueError:
        return 0.12


def whatsapp_verify_token() -> str:
    return env("WHATSAPP_VERIFY_TOKEN", "demo-verify-token")


def whatsapp_access_token() -> str:
    return env("WHATSAPP_ACCESS_TOKEN")


def whatsapp_phone_number_id() -> str:
    return env("WHATSAPP_PHONE_NUMBER_ID")


def whatsapp_api_version() -> str:
    return env("WHATSAPP_API_VERSION", "v21.0")


def whatsapp_api_base() -> str:
    return env("WHATSAPP_API_BASE", "https://graph.facebook.com")


def int_env(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


def whatsapp_app_secret() -> str:
    return env("WHATSAPP_APP_SECRET")


def inbox_password() -> str:
    return env("INBOX_PASSWORD")
