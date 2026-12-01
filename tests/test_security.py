import hashlib
import hmac as _hmac
import json

from .test_chat import chat

PAYLOAD = {"entry": [{"changes": [{"value": {"messages": [{"from": "56900000009", "type": "text", "text": {"body": "hola"}}]}}]}]}


def test_login_lockout_after_five_failures(client):
    for _ in range(5):
        assert client.post("/inbox/login", data={"password": "mala"}).status_code == 401
    r = client.post("/inbox/login", data={"password": "demo-inbox"})
    assert r.status_code == 429 and "Demasiados intentos" in r.text
    assert client.get("/api/appointments", headers={"X-Inbox-Password": "demo-inbox"}).status_code == 429


def test_header_failures_also_count(client):
    for _ in range(5):
        assert client.get("/api/appointments", headers={"X-Inbox-Password": "mala"}).status_code == 401
    assert client.get("/api/appointments", headers={"X-Inbox-Password": "demo-inbox"}).status_code == 429


def test_cookie_is_random_session_not_password_hash(client):
    r = client.post("/inbox/login", data={"password": "demo-inbox"}, follow_redirects=False)
    tok = r.cookies.get("inbox_auth")
    assert tok and len(tok) >= 32 and tok != hashlib.sha256(b"inbox:demo-inbox").hexdigest()
    assert client.get("/inbox").status_code == 200
    from fastapi.testclient import TestClient
    from app.main import create_app
    with TestClient(create_app(), cookies={"inbox_auth": hashlib.sha256(b"inbox:demo-inbox").hexdigest()}) as c2:
        assert c2.get("/inbox").status_code == 401


def test_cookie_secure_under_https_proxy(client):
    r = client.post("/inbox/login", data={"password": "demo-inbox"}, headers={"X-Forwarded-Proto": "https"}, follow_redirects=False)
    sc = r.headers["set-cookie"].lower()
    assert "secure" in sc and "httponly" in sc and "samesite=strict" in sc


def test_chat_rate_limit(make_client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    c = make_client("clinica")
    for _ in range(3):
        assert c.post("/chat", json={"message": "hola"}).status_code == 200
    assert c.post("/chat", json={"message": "hola"}).status_code == 429


def test_webhook_signature_required_when_secret_set(client, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "app-secret")
    raw = json.dumps(PAYLOAD).encode()
    h = {"content-type": "application/json"}
    assert client.post("/webhook/whatsapp", content=raw, headers=h).status_code == 403
    assert client.post("/webhook/whatsapp", content=raw, headers={**h, "X-Hub-Signature-256": "sha256=deadbeef"}).status_code == 403
    sig = "sha256=" + _hmac.new(b"app-secret", raw, "sha256").hexdigest()
    assert client.post("/webhook/whatsapp", content=raw, headers={**h, "X-Hub-Signature-256": sig}).status_code == 200
