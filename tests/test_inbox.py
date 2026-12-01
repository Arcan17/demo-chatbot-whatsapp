from .test_chat import chat


def test_requires_password(client):
    assert client.get("/inbox").status_code == 401
    assert client.get("/api/appointments").status_code == 401
    assert client.post("/inbox/handoffs/1/status", json={"status": "taken"}).status_code == 401


def test_login_and_view(client):
    sid = None
    for t in ["quiero una hora", "María Pérez", "limpieza", "tarde"]:
        sid = chat(client, t, sid)["session_id"]
    chat(client, "quiero hablar con una persona", sid)
    assert client.post("/inbox/login", data={"password": "mala"}).status_code == 401
    r = client.post("/inbox/login", data={"password": "demo-inbox"}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get("/inbox")
    assert page.status_code == 200
    assert "María Pérez" in page.text and "user_request" in page.text and "DATOS FICTICIOS" in page.text


def test_empty_password_locks(client, monkeypatch):
    monkeypatch.setenv("INBOX_PASSWORD", "")
    r = client.get("/inbox", headers={"X-Inbox-Password": ""})
    assert r.status_code == 401 and "bloqueada" in r.text


def test_status_update(client):
    j = chat(client, "reclamo")
    h = {"X-Inbox-Password": "demo-inbox"}
    assert client.post(f"/inbox/handoffs/{j['handoff_id']}/status", json={"status": "taken"}, headers=h).json()["status"] == "taken"
    assert client.post(f"/inbox/handoffs/{j['handoff_id']}/status", json={"status": "x"}, headers=h).status_code == 422
    assert client.post("/inbox/handoffs/999/status", json={"status": "taken"}, headers=h).status_code == 404
