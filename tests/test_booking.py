from .test_chat import chat


def _flow(c, steps):
    sid = None
    last = None
    for s in steps:
        last = chat(c, s, sid)
        sid = last["session_id"]
    return last, sid


def test_clinica_happy(client):
    last, _ = _flow(client, ["quiero una hora", "María Pérez", "limpieza", "tarde"])
    assert last["appointment_id"] and "SOLICITUD de hora" in last["reply"]
    assert "no es una reserva confirmada" in last["reply"].lower() and last["state"] == "idle"
    r = client.get("/api/appointments", headers={"X-Inbox-Password": "demo-inbox"}).json()
    assert r[0]["customer_name"] == "María Pérez" and r[0]["booking_type"] == "Limpieza"
    assert r[0]["preferred_slot"].startswith("Tarde")


def test_numeric_choices_and_sabado(client):
    last, _ = _flow(client, ["agendar", "Juan Soto", "2", "sábado"])
    assert last["appointment_id"] and "Sábado" in last["reply"]


def test_inmobiliaria_visita(make_client):
    c = make_client("inmobiliaria")
    j = chat(c, "quiero una visita")
    assert "visita" in j["reply"].lower() and j["state"] == "booking_name"
    j = chat(c, "Camila Rojas", j["session_id"])
    assert "tipo de visita" in j["reply"]
    j = chat(c, "casa", j["session_id"])
    j = chat(c, "mañana", j["session_id"])
    assert j["appointment_id"] and "SOLICITUD de visita" in j["reply"] and "Visita casa" in j["reply"]


def test_cancel(client):
    j, sid = _flow(client, ["quiero una hora", "Ana", "cancelar"])
    assert j["state"] == "idle" and j["appointment_id"] is None
    assert client.get("/api/appointments", headers={"X-Inbox-Password": "demo-inbox"}).json() == []


def test_como_pido_no_dispara_fsm(client):
    j = chat(client, "¿cómo pido una hora?")
    assert j["state"] == "idle" and "quiero una hora" in j["reply"]


def test_invalid_option_reprompts(client):
    j, _ = _flow(client, ["quiero una hora", "Ana", "xyzzy"])
    assert j["state"] == "booking_type" and "No reconocí" in j["reply"]
