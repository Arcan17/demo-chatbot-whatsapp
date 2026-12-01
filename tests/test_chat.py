def chat(c, msg, sid=None):
    r = c.post("/chat", json={"message": msg, "session_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


def test_health_info(client):
    h = client.get("/health").json()
    assert h["ok"] and h["business"] == "Clínica Dental Sonrisa Ejemplo" and h["faq_count"] >= 8
    assert h["llm_enabled"] is False
    i = client.get("/api/info").json()
    assert "FICTICIOS" in i["fiction_notice"] and i["booking"]["request_kind"] == "hora"


def test_index_banner(client):
    html = client.get("/").text
    assert "DATOS FICTICIOS" in html and "Clínica Dental Sonrisa Ejemplo" in html


def test_greeting_and_faq(client):
    j = chat(client, "Hola")
    assert "asistente virtual" in j["reply"] and "ficticio" in j["reply"].lower()
    sid = j["session_id"]
    assert "lunes a viernes" in chat(client, "¿Cuál es el horario?", sid)["reply"]
    assert "bonos" in chat(client, "¿Trabajan con Fonasa?", sid)["reply"]
    assert "$45.000" in chat(client, "cuanto cuesta una limpieza", sid)["reply"]


def test_validation(client):
    assert client.post("/chat", json={"message": ""}).status_code == 422
    assert client.post("/chat", json={"message": "   "}).status_code == 422
    assert client.post("/chat", json={"message": "x" * 4001}).status_code == 422


def test_session_created(client):
    j = chat(client, "hola")
    assert len(j["session_id"]) >= 8 and j["source"] == "web"
