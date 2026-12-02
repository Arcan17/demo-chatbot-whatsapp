"""Cliente nuevo = un .md nuevo en data/, sin tocar app/."""
import importlib
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    shutil.copy(Path(__file__).resolve().parent.parent / "data" / "_template_client.md", tmp_path / "acme.md")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_DATASET", "acme")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 't.db'}")
    from app import main
    importlib.reload(main)
    with TestClient(main.create_app()) as c:
        yield c


def chat(c, text, sid="s1"):
    return c.post("/chat", json={"session_id": sid, "message": text}).json()


def test_new_client_loads_and_answers_from_its_own_md(client):
    assert client.get("/health").json()["dataset"] == "acme"
    assert "09:00" in chat(client, "¿Cuál es el horario de atención?")["reply"]
    assert "10.000" in chat(client, "¿Cuánto cuesta el servicio A?", "s2")["reply"]


def test_new_client_booking_flow_uses_its_options(client):
    r = chat(client, "quiero una hora", "s3")["reply"]
    assert "solicitud de hora" in r
