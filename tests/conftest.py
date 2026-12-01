import os

import pytest

for k in ("OPENAI_API_KEY", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "FAQ_PATH", "DATABASE_URL"):
    os.environ.pop(k, None)

from app import db  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("DEMO_DATASET", "clinica")
    monkeypatch.setenv("INBOX_PASSWORD", "demo-inbox")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "demo-verify-token")
    for k in ("OPENAI_API_KEY", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "FAQ_PATH"):
        monkeypatch.delenv(k, raising=False)
    db.reset_engine()
    db.init_db()
    yield
    db.reset_engine("sqlite:///:memory:")


@pytest.fixture
def make_client(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    opened = []

    def _make(dataset: str = "clinica"):
        monkeypatch.setenv("DEMO_DATASET", dataset)
        c = TestClient(create_app())
        c.__enter__()
        opened.append(c)
        return c

    yield _make
    for c in opened:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client("clinica")
