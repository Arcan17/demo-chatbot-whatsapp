from app import whatsapp

PAYLOAD = {"entry": [{"changes": [{"value": {
    "metadata": {"phone_number_id": "123"},
    "contacts": [{"wa_id": "56900000009", "profile": {"name": "Cliente Demo"}}],
    "messages": [{"from": "56900000009", "id": "wamid.1", "type": "text", "text": {"body": "Hola"}}]}}]}]}


def test_verify_ok_and_bad(client):
    r = client.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "demo-verify-token", "hub.challenge": "abc"})
    assert r.status_code == 200 and r.text == "abc"
    r = client.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "mal", "hub.challenge": "abc"})
    assert r.status_code == 403


def test_post_sin_credenciales(client, caplog):
    import logging
    with caplog.at_level(logging.INFO):
        r = client.post("/webhook/whatsapp", json=PAYLOAD)
    assert r.status_code == 200
    assert any("sin credenciales" in m for m in caplog.messages)


def test_post_crea_solicitud_whatsapp(client):
    def msg(t):
        return {"entry": [{"changes": [{"value": {"messages": [{"from": "56900000009", "type": "text", "text": {"body": t}}]}}]}]}
    for t in ["quiero una hora", "Pedro", "limpieza", "mañana"]:
        assert client.post("/webhook/whatsapp", json=msg(t)).status_code == 200
    a = client.get("/api/appointments", headers={"X-Inbox-Password": "demo-inbox"}).json()
    assert a[0]["source"] == "whatsapp" and a[0]["phone"] == "56900000009"


def test_parse_ignora_status():
    status = {"entry": [{"changes": [{"value": {"statuses": [{"id": "x", "status": "delivered"}]}}]}]}
    assert whatsapp.parse_inbound(status) == []
    p = whatsapp.parse_inbound(PAYLOAD)
    assert p[0]["from"] == "56900000009" and p[0]["text"] == "Hola" and p[0]["name"] == "Cliente Demo"
    assert whatsapp.parse_inbound({}) == []


def test_invalid_json_400(client):
    assert client.post("/webhook/whatsapp", content=b"no json", headers={"content-type": "application/json"}).status_code == 400
