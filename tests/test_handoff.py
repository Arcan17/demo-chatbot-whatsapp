from .test_chat import chat

H = {"X-Inbox-Password": "demo-inbox"}


def test_explicit_phrase(client):
    j = chat(client, "quiero hablar con una persona")
    assert j["handoff_id"] and j["state"] == "handoff_pending"
    j2 = chat(client, "gracias", j["session_id"])
    assert "Quedó derivado" in j2["reply"] and j2["handoff_id"] is None


def test_irrelevant_first_no_handoff_then_second_yes(client):
    j = chat(client, "¿venden tokens de Bitcoin?")
    assert j["handoff_id"] is None and "No tengo ese dato" in j["reply"]
    j = chat(client, "¿y criptomonedas ethereum?", j["session_id"])
    assert j["handoff_id"] and j["state"] == "handoff_pending"


def test_complaint(client):
    j = chat(client, "Quiero hacer un reclamo")
    assert j["handoff_id"]


def test_volver_al_bot(client):
    j = chat(client, "ejecutivo")
    j = chat(client, "volver al bot", j["session_id"])
    assert j["state"] == "idle"
    assert "lunes a viernes" in chat(client, "horario", j["session_id"])["reply"]


def test_handoff_interrupts_booking_but_cancel_does_not(client):
    j = chat(client, "quiero una hora")
    j = chat(client, "hablar con un humano", j["session_id"])
    assert j["handoff_id"]


def test_staff_close_resumes_bot(client):
    j = chat(client, "hablar con alguien")
    hid = j["handoff_id"]
    assert client.post(f"/inbox/handoffs/{hid}/status", json={"status": "closed"}, headers=H).status_code == 200
    assert "lunes a viernes" in chat(client, "horario", j["session_id"])["reply"]
