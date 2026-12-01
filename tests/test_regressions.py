from .test_chat import chat


def test_name_with_handoff_word_does_not_hand_off(client):
    j = chat(client, "quiero una hora")
    j = chat(client, "Asesor Pérez", j["session_id"])
    assert j["state"] == "booking_type" and j["handoff_id"] is None
    j = chat(client, "quiero una hora")
    j = chat(client, "Operador Sur", j["session_id"])
    assert j["state"] == "booking_type"


def test_explicit_handoff_still_works_during_booking(client):
    j = chat(client, "quiero una hora")
    assert chat(client, "quiero hablar con una persona", j["session_id"])["handoff_id"]


def test_web_cannot_use_whatsapp_session_ids(client):
    for sid in ("wa:56900000009", "a b", "x/../y"):
        assert client.post("/chat", json={"message": "hola", "session_id": sid}).status_code == 422
    assert client.post("/chat", json={"message": "hola", "session_id": "abc-123_X"}).status_code == 200
